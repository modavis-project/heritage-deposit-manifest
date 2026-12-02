package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"crypto/md5"
	"crypto/sha1"
	"crypto/sha256"
	"crypto/sha512"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"hash"
	"io"
	"os"
	"path/filepath"
	"strings"
)

var supported = map[string]func() hash.Hash{"md5": md5.New, "sha1": sha1.New, "sha256": sha256.New, "sha384": sha512.New384, "sha512": sha512.New}

func digestSet(n node) (map[string]string, error) {
	seen := map[string]bool{}
	result := map[string]string{"sha256": n.SHA}
	for _, d := range n.Hashes {
		if d.Algorithm == "" || d.Value == "" || seen[d.Algorithm] || d.Algorithm == "sha256" && d.Value != n.SHA {
			return nil, errors.New("duplicate or contradictory supplementary digest")
		}
		seen[d.Algorithm] = true
		if makeHash := supported[d.Algorithm]; makeHash != nil {
			decoded, e := hex.DecodeString(d.Value)
			if e != nil || len(decoded) != makeHash().Size() || strings.ToLower(d.Value) != d.Value {
				return nil, errors.New("malformed supplementary digest")
			}
		}
		result[d.Algorithm] = d.Value
	}
	return result, nil
}

func verifyBytes(reader io.Reader, n node, budget *int64) error {
	size, e := assetSize(n)
	if e != nil {
		return e
	}
	if size > maxAsset || *budget > maxSelectedBytes-size {
		return errors.New("selected bytes exceed local limits")
	}
	*budget += size
	targets, e := digestSet(n)
	if e != nil {
		return e
	}
	hashes := map[string]hash.Hash{}
	sinks := []io.Writer{}
	for algo := range targets {
		makeHash := supported[algo]
		if makeHash == nil {
			return fmt.Errorf("unsupported supplementary digest %q", algo)
		}
		h := makeHash()
		hashes[algo] = h
		sinks = append(sinks, h)
	}
	count, e := io.Copy(io.MultiWriter(sinks...), io.LimitReader(reader, size+1))
	if e != nil {
		return e
	}
	if count != size {
		return errors.New("asset length mismatch")
	}
	for alg, h := range hashes {
		if hex.EncodeToString(h.Sum(nil)) != targets[alg] {
			return fmt.Errorf("asset %s mismatch", alg)
		}
	}
	return nil
}

// Validate the real central-directory count and size before archive/zip creates
// ZipFile objects. ZIP64 data is accepted within the same local resource bounds.
func directoryBounds(f *os.File, size int64) error {
	limit := min(size, 65557)
	tail := make([]byte, limit)
	if _, e := f.ReadAt(tail, size-limit); e != nil {
		return e
	}
	off := bytes.LastIndex(tail, []byte("PK\x05\x06"))
	if off < 0 || len(tail)-off < 22 {
		return errors.New("no ZIP end record")
	}
	h := tail[off:]
	le := binary.LittleEndian
	if int(le.Uint16(h[20:]))+22 != len(h) {
		return errors.New("ambiguous ZIP end record")
	}
	end := size - limit + int64(off)
	count := uint64(le.Uint16(h[10:]))
	length := uint64(le.Uint32(h[12:]))
	if le.Uint16(h[4:]) != 0 || le.Uint16(h[6:]) != 0 || uint64(le.Uint16(h[8:])) != count {
		return errors.New("split ZIP is unsupported")
	}
	if end >= 20 {
		var loc [20]byte
		if _, e := f.ReadAt(loc[:], end-20); e != nil {
			return e
		}
		if string(loc[:4]) == "PK\x06\x07" {
			start := le.Uint64(loc[8:])
			if le.Uint32(loc[4:]) != 0 || le.Uint32(loc[16:]) != 1 || end < 76 || start != uint64(end-76) {
				return errors.New("unsupported ZIP64 locator")
			}
			var z [56]byte
			if _, e := f.ReadAt(z[:], int64(start)); e != nil {
				return e
			}
			if string(z[:4]) != "PK\x06\x06" || le.Uint64(z[4:]) != 44 || le.Uint32(z[16:]) != 0 || le.Uint32(z[20:]) != 0 || le.Uint64(z[24:]) != le.Uint64(z[32:]) {
				return errors.New("invalid ZIP64 end record")
			}
			count = le.Uint64(z[32:])
			length = le.Uint64(z[40:])
			end = int64(start)
		}
	}
	if count > maxFiles || length > 64<<20 || length > uint64(end) {
		return errors.New("ZIP directory exceeds local limits")
	}
	central := bufio.NewReader(io.NewSectionReader(f, end-int64(length), int64(length)))
	var hdr [46]byte
	var consumed uint64
	for i := uint64(0); i < count; i++ {
		if _, e := io.ReadFull(central, hdr[:]); e != nil {
			return e
		}
		if string(hdr[:4]) != "PK\x01\x02" {
			return errors.New("invalid ZIP central directory")
		}
		extra := int(le.Uint16(hdr[28:])) + int(le.Uint16(hdr[30:])) + int(le.Uint16(hdr[32:]))
		if _, e := central.Discard(extra); e != nil {
			return e
		}
		consumed += 46 + uint64(extra)
	}
	if consumed != length {
		return errors.New("ZIP directory entries differ from declared count")
	}
	return nil
}

// ZIP names use UTF-8 when bit 11 is set; the historical fallback is IBM CP437.
var cp437 = []rune(`ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■ `)

func zipName(entry *zip.File) string {
	if entry.Flags&0x800 != 0 {
		return entry.Name
	}
	var out strings.Builder
	for i := 0; i < len(entry.Name); i++ {
		b := entry.Name[i]
		if b < 128 {
			out.WriteByte(b)
		} else {
			out.WriteRune(cp437[b-128])
		}
	}
	return out.String()
}

// A fresh handle binds hashing and any subsequent ZIP reads to the same file.
func (r record) verifiedFile(n node, budget *int64) (*os.File, os.FileInfo, error) {
	if n.Class != "file" {
		return nil, nil, errors.New("expected a deposited file")
	}
	key, err := rawKey(n.ID)
	if err != nil {
		return nil, nil, err
	}
	f, err := safeFile(filepath.Join(r.dir, key))
	if err != nil {
		return nil, nil, err
	}
	before, err := f.Stat()
	if err == nil {
		var size int64
		size, err = assetSize(n)
		if err == nil && size != before.Size() {
			err = errors.New("root file length mismatch")
		}
		if err == nil {
			err = verifyBytes(f, n, budget)
		}
	}
	if err != nil {
		f.Close()
		return nil, nil, err
	}
	return f, before, nil
}

func unchangedFile(path string, before os.FileInfo) error {
	after, e := os.Lstat(path)
	if e != nil || !os.SameFile(before, after) || before.Size() != after.Size() || !before.ModTime().Equal(after.ModTime()) {
		return errors.New("source changed while reading")
	}
	return nil
}

// Validate every physical name. In a complete inventory also reconcile every
// named member and size before selecting an entry.
func (r record) zipEntries(f *os.File, size int64, carrier node) (map[string]*zip.File, error) {
	if e := directoryBounds(f, size); e != nil {
		return nil, e
	}
	z, e := zip.NewReader(f, size)
	if e != nil {
		return nil, e
	}
	expected := r.memberPaths[carrier.ID]
	complete := carrier.Inventory == "complete"
	actual := make(map[string]*zip.File, len(z.File))
	names := nameTree{}
	for _, entry := range z.File {
		name := zipName(entry)
		isDir := strings.HasSuffix(name, "/")
		if isDir {
			name = strings.TrimSuffix(name, "/")
		}
		if e = names.add(name, isDir); e != nil {
			return nil, e
		}
		if entry.Flags&1 != 0 || (!isDir && !entry.Mode().IsRegular()) || (isDir && entry.Mode().Type() != os.ModeDir) {
			return nil, errors.New("unsafe ZIP entry type")
		}
		if isDir {
			if entry.UncompressedSize64 != 0 {
				return nil, errors.New("nonempty ZIP directory")
			}
			continue
		}
		if entry.Method != zip.Store && entry.Method != zip.Deflate {
			return nil, errors.New("unsupported ZIP compression method")
		}
		if complete {
			id, ok := expected[name]
			if !ok {
				return nil, errors.New("unlisted archive member")
			}
			declared, e := assetSize(r.graph[id])
			if e != nil || entry.UncompressedSize64 != uint64(declared) {
				return nil, errors.New("archive member size differs from declaration")
			}
		}
		actual[name] = entry
	}
	if complete && len(actual) != len(expected) {
		return nil, errors.New("missing archive member")
	}
	return actual, nil
}

func openZipEntry(entry *zip.File, size int64) (io.ReadCloser, error) {
	if entry.UncompressedSize64 > 32<<30 || entry.CompressedSize64 > uint64(size) || entry.UncompressedSize64 > max(uint64(1), entry.CompressedSize64)*2000 {
		return nil, errors.New("selected ZIP member exceeds expansion limits")
	}
	return entry.Open()
}

func (r record) verifyGroup(parent string, selected []node, budget *int64) error {
	carrier := r.graph[parent]
	f, before, e := r.verifiedFile(carrier, budget)
	if e != nil {
		return e
	}
	defer f.Close()
	var entries map[string]*zip.File
	for _, n := range selected {
		if n.Class != "member" {
			continue
		}
		if carrier.Inventory != "complete" {
			return errors.New("member has no complete transport carrier")
		}
		if entries == nil {
			entries, e = r.zipEntries(f, before.Size(), carrier)
			if e != nil {
				return e
			}
		}
		rd, e := openZipEntry(entries[n.Member], before.Size())
		if e != nil {
			return e
		}
		err := verifyBytes(rd, n, budget)
		closeErr := rd.Close()
		if err != nil {
			return err
		}
		if closeErr != nil {
			return closeErr
		}
	}
	return unchangedFile(f.Name(), before)
}
