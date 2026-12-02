// Consume a file-scoped HDM collection index and verify one exact logical key.
package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/netip"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

const collectionProfile = "https://modavis-project.github.io/heritage-deposit-manifest/collection-index/1.0/"
const indexLimit = 1 << 30
const expandedIndexLimit = 2 << 30
const recordLineLimit = 64 << 20
const indexLineLimit = 64 << 10
const locatorLimit = 2_000_000

var urnPrefix = regexp.MustCompile("^urn:[A-Za-z0-9][A-Za-z0-9-]{0,30}[A-Za-z0-9]:.+$")
var badEscape = regexp.MustCompile("~([^01]|$)")

type lineSelector struct {
	Line                   int64
	Pointer, Bytes, SHA256 string
}
type locator struct {
	Namespace, ID, Carrier, Member, MemberBytes, MemberSHA256 string
	Selector                                                  *lineSelector
}
type collectionClaim struct {
	index    node
	carriers map[string]node
}

// The descriptor's root keys are URI-encoded; locator carrier names are raw.
func (r record) collectionBinding(id string) (collectionClaim, error) {
	n := r.graph[id]
	claim := collectionClaim{n, map[string]node{}}
	var profileRef map[string]string
	if n.Class != "file" || json.Unmarshal(n.CollectionProfile, &profileRef) != nil || len(profileRef) != 1 || profileRef["@id"] != collectionProfile ||
		!slices.Contains(n.Roles, "collection-index") || (n.MIME != "application/gzip" && n.MIME != "application/x-ndjson") {
		return claim, errors.New("unsupported collection index declaration")
	}
	var refs []map[string]string
	if json.Unmarshal(n.CollectionCarriers, &refs) != nil || refs == nil {
		return claim, errors.New("collection index needs a carrier reference array")
	}
	for _, v := range refs {
		id := v["@id"]
		key, e := rawKey(id)
		target := r.graph[id]
		if e != nil || len(v) != 1 || target.Class != "file" || target.MIME != "application/zip" {
			return claim, errors.New("invalid bound ZIP carrier")
		}
		if _, ok := claim.carriers[key]; ok {
			return claim, errors.New("duplicate carrier binding")
		}
		claim.carriers[key] = target
	}
	return claim, nil
}

func validNamespace(ns string) bool {
	if !utf8.ValidString(ns) || strings.ContainsAny(ns, "<>\"{}|\\^`") || strings.IndexFunc(ns, func(r rune) bool { return unicode.IsControl(r) || unicode.IsSpace(r) }) >= 0 {
		return false
	}
	if _, e := url.PathUnescape(ns); e != nil {
		return false
	}
	if urnPrefix.MatchString(ns) {
		return true
	}
	authority, ok := strings.CutPrefix(ns, "https://")
	if !ok {
		return false
	}
	if end := strings.IndexAny(authority, "/?#"); end >= 0 {
		authority = authority[:end]
	}
	if strings.ContainsRune(authority, '%') {
		return false
	}
	p, e := url.Parse(ns)
	if e != nil || p.Hostname() == "" || p.User != nil || strings.HasSuffix(p.Host, ":") {
		return false
	}
	if strings.HasPrefix(p.Host, "[") {
		ip, err := netip.ParseAddr(p.Hostname())
		if err != nil || !ip.Is6() {
			return false
		}
	} else if strings.ContainsAny(p.Hostname(), "[]:") {
		return false
	}
	if port := p.Port(); port != "" {
		n, err := strconv.ParseUint(port, 10, 16)
		if err != nil || n < 1 {
			return false
		}
	}
	return true
}

// encoding/json normally replaces unpaired escaped surrogates with U+FFFD.
// Reject those before decoding so they cannot alias a different collection ID.
func scalarEscapes(data []byte) bool {
	for i := 0; i < len(data); i++ {
		if data[i] != '\\' {
			continue
		}
		i++
		if i >= len(data) {
			return false
		}
		if data[i] != 'u' {
			continue
		}
		if i+4 >= len(data) {
			return false
		}
		v, e := strconv.ParseUint(string(data[i+1:i+5]), 16, 16)
		if e != nil {
			return false
		}
		i += 4
		if v >= 0xdc00 && v <= 0xdfff {
			return false
		}
		if v >= 0xd800 && v <= 0xdbff {
			if i+6 >= len(data) || data[i+1] != '\\' || data[i+2] != 'u' {
				return false
			}
			w, e := strconv.ParseUint(string(data[i+3:i+7]), 16, 16)
			if e != nil || w < 0xdc00 || w > 0xdfff {
				return false
			}
			i += 6
		}
	}
	return true
}

// Read a complete terminated line with a per-line cap without allocating the
// cap for each small record. Stop at LF exactly; bytes include that delimiter.
func nextLine(r *bufio.Reader, limit int) ([]byte, error) {
	var line []byte
	for {
		chunk, err := r.ReadSlice('\n')
		if len(line)+len(chunk) > limit {
			return nil, errors.New("collection line exceeds local limit")
		}
		line = append(line, chunk...)
		if errors.Is(err, bufio.ErrBufferFull) {
			continue
		}
		if errors.Is(err, io.EOF) && len(line) > 0 {
			return nil, errors.New("unterminated collection line")
		}
		return line, err
	}
}

func lineObject(line []byte) (map[string]any, error) {
	if !utf8.Valid(line) || bytes.IndexByte(line, '\r') >= 0 || !scalarEscapes(line) {
		return nil, errors.New("invalid Unicode or raw CR in JSON line")
	}
	dec := json.NewDecoder(bytes.NewReader(line))
	dec.UseNumber()
	if err := checkValue(dec, 0); err != nil {
		return nil, err
	}
	if _, err := dec.Token(); err != io.EOF {
		return nil, errors.New("trailing data in JSON line")
	}
	dec = json.NewDecoder(bytes.NewReader(line))
	dec.UseNumber()
	var obj map[string]any
	if e := dec.Decode(&obj); e != nil || obj == nil {
		return nil, errors.New("expected JSON object")
	}
	return obj, nil
}

func stringValue(obj map[string]any, key string) string { v, _ := obj[key].(string); return v }

func sizeClaim(size, digest string) (uint64, error) {
	n, e := strconv.ParseUint(size, 10, 64)
	if e != nil || strconv.FormatUint(n, 10) != size || !shaPattern.MatchString(digest) {
		return 0, errors.New("invalid collection size or digest")
	}
	return n, nil
}

func parseLocator(line []byte) (locator, error) {
	obj, e := lineObject(line)
	if e != nil {
		return locator{}, e
	}
	r := locator{Namespace: stringValue(obj, "namespace"), ID: stringValue(obj, "id"), Carrier: stringValue(obj, "carrier"), Member: stringValue(obj, "member"), MemberBytes: stringValue(obj, "memberBytes"), MemberSHA256: stringValue(obj, "memberSha256")}
	if !validNamespace(r.Namespace) || r.ID == "" || safePath(r.Carrier, true) != nil || safePath(r.Member, false) != nil {
		return r, errors.New("invalid collection name or locator")
	}
	n, e := sizeClaim(r.MemberBytes, r.MemberSHA256)
	if e != nil {
		return r, e
	}
	raw, present := obj["selector"]
	if !present && len(obj) == 6 {
		return r, nil
	}
	sel, ok := raw.(map[string]any)
	if len(obj) != 7 || !ok || len(sel) != 4 {
		return r, errors.New("unexpected locator or selector fields")
	}
	lineNumber, ok := sel["line"].(json.Number)
	if !ok {
		return r, errors.New("invalid selector line")
	}
	at, e := lineNumber.Int64()
	if e != nil || at < 1 || at >= 1<<53 {
		return r, errors.New("invalid selector line")
	}
	s := lineSelector{at, stringValue(sel, "pointer"), stringValue(sel, "bytes"), stringValue(sel, "sha256")}
	count, e := sizeClaim(s.Bytes, s.SHA256)
	if e != nil || count == 0 || count > n || !strings.HasPrefix(s.Pointer, "/") || badEscape.MatchString(s.Pointer) {
		return r, errors.New("invalid selected line claim")
	}
	r.Selector = &s
	return r, nil
}

func (r record) findRow(binding collectionClaim, ns, id string, budget *int64) (locator, int, error) {
	var choice locator
	index := binding.index
	size, e := assetSize(index)
	if e != nil || size > indexLimit {
		return choice, 0, errors.New("stored index exceeds local size limit")
	}
	f, before, e := r.verifiedFile(index, budget)
	if e != nil {
		return choice, 0, e
	}
	defer f.Close()
	var stream io.Reader = io.NewSectionReader(f, 0, size)
	if index.MIME == "application/gzip" {
		gz, e := gzip.NewReader(stream)
		if e != nil {
			return choice, 0, e
		}
		defer gz.Close()
		stream = gz
	}
	reader := bufio.NewReader(stream)
	var taken int64
	var prevNS, prevID string
	count := 0
	for {
		line, e := nextLine(reader, indexLineLimit)
		if e == io.EOF {
			break
		}
		if e != nil {
			return choice, count, e
		}
		count++
		taken += int64(len(line))
		if count > locatorLimit || taken > expandedIndexLimit {
			return choice, count, errors.New("collection index exceeds local decoding limits")
		}
		row, e := parseLocator(line)
		if e != nil {
			return choice, count, fmt.Errorf("index row %d: %w", count, e)
		}
		if row.Namespace < prevNS || (row.Namespace == prevNS && row.ID <= prevID) {
			return choice, count, errors.New("unordered or duplicate collection key")
		}
		prevNS, prevID = row.Namespace, row.ID
		carrier, ok := binding.carriers[row.Carrier]
		if !ok {
			return choice, count, errors.New("unbound carrier")
		}
		if carrier.Inventory == "complete" {
			m := r.graph[r.memberPaths[carrier.ID][row.Member]]
			if m.Class != "member" || m.SHA != row.MemberSHA256 || m.Size != row.MemberBytes {
				return choice, count, errors.New("row disagrees with complete carrier inventory")
			}
		}
		if ns == row.Namespace && id == row.ID {
			choice = row
		}
	}
	if e = unchangedFile(f.Name(), before); e != nil {
		return choice, count, e
	}
	if choice.ID == "" {
		return choice, count, errors.New("collection key absent from verified index")
	}
	return choice, count, nil
}

func pointerString(obj map[string]any, ptr string) (string, bool) {
	var value any = obj
	for _, part := range strings.Split(ptr[1:], "/") {
		key := strings.ReplaceAll(strings.ReplaceAll(part, "~1", "/"), "~0", "~")
		switch val := value.(type) {
		case map[string]any:
			value = val[key]
		case []any:
			i, e := strconv.Atoi(key)
			if e != nil || i < 0 || i >= len(val) || strconv.Itoa(i) != key {
				return "", false
			}
			value = val[i]
		default:
			return "", false
		}
	}
	s, ok := value.(string)
	return s, ok
}

func readSelected(row locator, entry *zip.File, carrierBytes int64, sink io.Writer, budget *int64) error {
	n, e := sizeClaim(row.MemberBytes, row.MemberSHA256)
	if e != nil || n != entry.UncompressedSize64 {
		return errors.New("collection member length differs")
	}
	input, e := openZipEntry(entry, carrierBytes)
	if e != nil {
		return e
	}
	defer input.Close()
	member := node{fileProperties: fileProperties{Size: row.MemberBytes, SHA: row.MemberSHA256}}
	if row.Selector == nil {
		return verifyBytes(io.TeeReader(input, sink), member, budget)
	}
	// The full uncompressed member is independently hashed, including all
	// unselected rows. A wrong neighbouring line or carrier invalidates export.
	if n > uint64(maxSelectedBytes-*budget) {
		return errors.New("selected member exceeds local budget")
	}
	*budget += int64(n)
	h := sha256.New()
	buf := bufio.NewReader(io.TeeReader(io.LimitReader(input, int64(n)+1), h))
	var count, at int64
	matched := false
	for {
		line, e := nextLine(buf, recordLineLimit)
		if e == io.EOF {
			break
		}
		if e != nil {
			return e
		}
		count += int64(len(line))
		at++
		obj, e := lineObject(line)
		if e != nil {
			return fmt.Errorf("invalid JSONL block at line %d: %w", at, e)
		}
		if at == row.Selector.Line {
			id, ok := pointerString(obj, row.Selector.Pointer)
			digest := sha256.Sum256(line)
			if !ok || id != row.ID || strconv.Itoa(len(line)) != row.Selector.Bytes || hex.EncodeToString(digest[:]) != row.Selector.SHA256 {
				return errors.New("selected line identity or fixity differs")
			}
			if _, e = sink.Write(line); e != nil {
				return e
			}
			matched = true
		}
	}
	if !matched || count != int64(n) || hex.EncodeToString(h.Sum(nil)) != row.MemberSHA256 {
		return errors.New("missing selected line or invalid block fixity")
	}
	return nil
}

func (r record) collection(index, ns, id string, sink io.Writer) (map[string]any, error) {
	if !validNamespace(ns) || id == "" || !utf8.ValidString(id) {
		return nil, errors.New("invalid collection query")
	}
	binding, e := r.collectionBinding(index)
	if e != nil {
		return nil, e
	}
	var budget int64
	row, count, e := r.findRow(binding, ns, id, &budget)
	if e != nil {
		return nil, e
	}
	carrier := binding.carriers[row.Carrier]
	f, before, e := r.verifiedFile(carrier, &budget)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	entries, e := r.zipEntries(f, before.Size(), carrier)
	if e != nil {
		return nil, e
	}
	entry := entries[row.Member]
	if entry == nil {
		return nil, errors.New("member absent from carrier")
	}
	if e = readSelected(row, entry, before.Size(), sink, &budget); e != nil {
		return nil, e
	}
	if e = unchangedFile(f.Name(), before); e != nil {
		return nil, e
	}
	size, _ := strconv.ParseUint(row.MemberBytes, 10, 64)
	result := map[string]any{"scope": "selected-item", "descriptorSha256": r.descriptorSHA, "indexId": index, "indexSha256": binding.index.SHA, "rows": count,
		"namespace": ns, "id": id, "carrier": row.Carrier, "carrierSha256": carrier.SHA, "member": row.Member, "memberBytes": size, "memberSha256": row.MemberSHA256,
		"selectedBytes": size, "selectedSha256": row.MemberSHA256}
	if row.Selector != nil {
		n, _ := strconv.ParseUint(row.Selector.Bytes, 10, 64)
		result["line"] = row.Selector.Line
		result["selectedBytes"] = n
		result["selectedSha256"] = row.Selector.SHA256
	}
	return result, nil
}

// Optional export uses a private temporary file and an exclusive final link.
// Only a successful receipt permits the verified bytes to become visible.
func collectionCommand(args []string, out io.Writer) error {
	if len(args) != 4 && (len(args) != 6 || args[4] != "--output") {
		return errors.New("usage: hdm-read collection DIRECTORY INDEX-ID NAMESPACE ID [--output NEW-FILE]")
	}
	r, e := openRecord(args[0])
	if e != nil {
		return e
	}
	var sink io.Writer = io.Discard
	var tmp *os.File
	var dest string
	if len(args) == 6 {
		dest = args[5]
		packageRoot, e := os.Stat(args[0])
		if e != nil {
			return e
		}
		parent, e := filepath.EvalSymlinks(filepath.Dir(dest))
		if e != nil {
			return e
		}
		parent, e = filepath.Abs(parent)
		if e != nil {
			return e
		}
		// Compare actual directories so aliases and separate Windows volumes
		// use the same containment check.
		for directory := parent; ; directory = filepath.Dir(directory) {
			info, err := os.Stat(directory)
			if err != nil {
				return err
			}
			if os.SameFile(packageRoot, info) {
				return errors.New("collection export must be outside the package")
			}
			if filepath.Dir(directory) == directory {
				break
			}
		}
		dest = filepath.Join(parent, filepath.Base(dest))
		tmp, e = os.CreateTemp(parent, ".hdm-item-*")
		if e != nil {
			return e
		}
		defer os.Remove(tmp.Name())
		defer tmp.Close()
		sink = tmp
	}
	receipt, e := r.collection(args[1], args[2], args[3], sink)
	if e != nil {
		return e
	}
	if tmp != nil {
		if e = tmp.Close(); e != nil {
			return e
		}
		if e = os.Link(tmp.Name(), dest); e != nil {
			return e
		}
	}
	return json.NewEncoder(out).Encode(receipt)
}
