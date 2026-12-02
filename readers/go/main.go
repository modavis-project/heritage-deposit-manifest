// Command hdm-read discovers representations and verifies selected file bytes offline.
// A complete-package verification requires comparing every deposited bitstream.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strconv"
	"strings"
	"unicode/utf8"
)

const profile = "https://modavis-project.github.io/heritage-deposit-manifest/1.0/"
const base = "https://w3id.org/ro/crate/1.3"
const descriptor = "ro-crate-metadata.json"
const maxDocument = 64 << 20
const maxAsset int64 = 64 << 30
const maxFiles = 100_000
const maxSelectedBytes int64 = 128 << 30

var mimePattern = regexp.MustCompile(`^[a-z0-9][a-z0-9!#$&^_.+-]{0,126}/[a-z0-9][a-z0-9!#$&^_.+-]{0,126}$`)
var shaPattern = regexp.MustCompile(`^[0-9a-f]{64}$`)

type ref struct {
	ID string `json:"@id"`
}
type digest struct {
	Algorithm string `json:"hdm:algorithm"`
	Value     string `json:"hdm:value"`
}
type fileProperties struct {
	CollectionProfile  json.RawMessage `json:"conformsTo"`
	CollectionCarriers json.RawMessage `json:"about"`
	Parent             ref             `json:"isPartOf"`
	Member             string          `json:"hdm:memberPath"`
	Inventory          string          `json:"hdm:inventory"`
	MIME               string          `json:"encodingFormat"`
	Size               string          `json:"contentSize"`
	SHA                string          `json:"sha256"`
	Hashes             []digest        `json:"hdm:hashes"`
	Roles              []string        `json:"hdm:roles"`
	Requires           []ref           `json:"dct:requires"`
}
type viewProperties struct {
	Kind  string `json:"hdm:representationType"`
	Entry ref    `json:"mainEntity"`
	About ref    `json:"about"`
	Thumb ref    `json:"thumbnail"`
	Page  ref    `json:"mainEntityOfPage"`
}
type node struct {
	ID, Name, Class string
	ExtraTypes      []string
	Parts           []ref
	// Decode these alternative JSON-LD shapes only after resolving @type.
	fileProperties `json:"-"`
	viewProperties `json:"-"`
}
type record struct {
	descriptorSHA string
	graph         map[string]node
	dir           string
	memberPaths   map[string]map[string]string
}

func safeFile(path string) (*os.File, error) {
	info, err := os.Lstat(path)
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() {
		return nil, errors.New("expected regular file")
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	current, err := f.Stat()
	if err != nil || !os.SameFile(info, current) || !current.Mode().IsRegular() {
		f.Close()
		return nil, errors.New("file changed on opening")
	}
	return f, nil
}

// Standard JSON decoding accepts duplicate keys; inventory claims must be unambiguous.
func checkValue(dec *json.Decoder, depth int) error {
	if depth > 128 {
		return errors.New("JSON structure exceeds reader depth limit")
	}
	tok, err := dec.Token()
	if err != nil {
		return err
	}
	delim, ok := tok.(json.Delim)
	if !ok {
		return nil
	}
	keys := map[string]bool{}
	for dec.More() {
		if delim == '{' {
			key, err := dec.Token()
			if err != nil {
				return err
			}
			s, ok := key.(string)
			if !ok || keys[s] {
				return errors.New("duplicate or invalid JSON key")
			}
			keys[s] = true
		}
		if err := checkValue(dec, depth+1); err != nil {
			return err
		}
	}
	_, err = dec.Token()
	return err
}

func ids(refs []ref) (map[string]bool, error) {
	seen := map[string]bool{}
	for _, r := range refs {
		if r.ID == "" || seen[r.ID] {
			return nil, errors.New("empty or duplicate reference")
		}
		seen[r.ID] = true
	}
	return seen, nil
}
func isAsset(n node) bool { return n.Class == "file" || n.Class == "member" }
func fieldClass(typ json.RawMessage) (string, []string, error) {
	var s string
	if err := json.Unmarshal(typ, &s); err == nil && s != "" {
		if s == "File" {
			return "file", []string{s}, nil
		}
		if s != "hdm:ArchiveMember" && s != "hdm:Representation" {
			return "context", []string{s}, nil
		}
	}
	var a []string
	if err := json.Unmarshal(typ, &a); err != nil || len(a) == 0 {
		return "", nil, errors.New("invalid node type")
	}
	switch {
	case slices.Equal(a, []string{"File", "hdm:ArchiveMember"}):
		return "member", a, nil
	case slices.Equal(a, []string{"CreativeWork", "hdm:Representation"}):
		return "representation", a, nil
	case slices.Contains(a, "File") || slices.Contains(a, "hdm:ArchiveMember") || slices.Contains(a, "hdm:Representation"):
		return "", nil, errors.New("noncanonical profile type")
	}
	return "context", a, nil
}

func openRecord(dir string) (record, error) {
	r := record{dir: dir, graph: map[string]node{}, memberPaths: map[string]map[string]string{}}
	dinfo, err := os.Lstat(dir)
	if err != nil || !dinfo.IsDir() {
		return r, errors.New("expected a regular package directory")
	}
	f, err := safeFile(filepath.Join(dir, descriptor))
	if err != nil {
		return r, err
	}
	defer f.Close()
	b, err := io.ReadAll(io.LimitReader(f, maxDocument+1))
	if err != nil || len(b) > maxDocument || !utf8.Valid(b) {
		return r, errors.New("descriptor exceeds limit or is not UTF-8")
	}
	r.descriptorSHA = fmt.Sprintf("%x", sha256.Sum256(b))
	dec := json.NewDecoder(bytes.NewReader(b))
	dec.UseNumber()
	if err = checkValue(dec, 0); err != nil {
		return r, err
	}
	var doc struct {
		Context []string          `json:"@context"`
		Graph   []json.RawMessage `json:"@graph"`
	}
	if err = json.Unmarshal(b, &doc); err != nil {
		return r, err
	}
	if !slices.Equal(doc.Context, []string{base + "/context", profile + "context.jsonld"}) {
		return r, errors.New("unsupported descriptor contexts")
	}
	var root struct {
		Type    string          `json:"@type"`
		Profile ref             `json:"conformsTo"`
		Parts   []ref           `json:"hasPart"`
		Main    json.RawMessage `json:"mainEntity"`
		License ref             `json:"license"`
	}
	var meta struct {
		Type  string `json:"@type"`
		About ref    `json:"about"`
		Base  ref    `json:"conformsTo"`
	}
	for _, raw := range doc.Graph {
		var tag struct {
			ID   string          `json:"@id"`
			Type json.RawMessage `json:"@type"`
			Name json.RawMessage `json:"name"`
		}
		if err = json.Unmarshal(raw, &tag); err != nil || tag.ID == "" {
			return r, errors.New("entity has no ID or invalid type/name")
		}
		if _, ok := r.graph[tag.ID]; ok {
			return r, errors.New("duplicate entity ID")
		}
		class, types, err := fieldClass(tag.Type)
		if err != nil {
			return r, err
		}
		n := node{ID: tag.ID, Class: class, ExtraTypes: types}
		switch tag.ID {
		case "./":
			err = json.Unmarshal(raw, &root)
		case descriptor:
			err = json.Unmarshal(raw, &meta)
		default:
			if class != "context" {
				var shared struct {
					Parts []ref  `json:"hasPart"`
					Name  string `json:"name"`
				}
				if err = json.Unmarshal(raw, &shared); err != nil {
					return r, err
				}
				n.Name, n.Parts = shared.Name, shared.Parts
				if class == "representation" {
					err = json.Unmarshal(raw, &n.viewProperties)
				} else {
					err = json.Unmarshal(raw, &n.fileProperties)
				}
			}
		}
		if err != nil {
			return r, err
		}
		r.graph[tag.ID] = n
	}
	if root.Type != "Dataset" || root.Profile.ID != profile || root.Parts == nil || root.License.ID == "" || r.graph[root.License.ID].ID == "" || meta.Type != "CreativeWork" || meta.About.ID != "./" || meta.Base.ID != base || !slices.Equal(r.graph[profile].ExtraTypes, []string{"CreativeWork", "Profile"}) {
		return r, errors.New("unrecognized root, descriptor, terms or profile")
	}
	if len(root.Main) > 0 {
		var main []ref
		if root.Main[0] == '[' {
			err = json.Unmarshal(root.Main, &main)
		} else {
			var one ref
			err = json.Unmarshal(root.Main, &one)
			main = []ref{one}
		}
		if err != nil {
			return r, err
		}
		if _, err = ids(main); err != nil {
			return r, err
		}
		for _, v := range main {
			if r.graph[v.ID].Class != "representation" {
				return r, errors.New("invalid root mainEntity")
			}
		}
	}
	listed, err := ids(root.Parts)
	if err != nil {
		return r, err
	}
	return r, r.checkGraph(listed)
}

func (r record) checkGraph(roots map[string]bool) error {
	rootNames := nameTree{}
	files, members := 0, 0
	for id, n := range r.graph {
		if !isAsset(n) {
			continue
		}
		if _, err := assetSize(n); err != nil {
			return err
		}
		if _, err := digestSet(n); err != nil {
			return err
		}
		if n.Name == "" || !mimePattern.MatchString(n.MIME) || len(n.Roles) == 0 {
			return errors.New("missing or malformed file description")
		}
		if _, err := ids(n.Requires); err != nil {
			return err
		}
		for _, dep := range n.Requires {
			if dep.ID == id || !isAsset(r.graph[dep.ID]) {
				return errors.New("invalid dependency target")
			}
		}
		if n.Class == "member" {
			members++
			if !strings.HasPrefix(id, "#") || n.Inventory != "" || n.Parts != nil || safePath(n.Member, false) != nil {
				return errors.New("invalid member locator")
			}
			continue
		}
		files++
		if !roots[id] || n.Member != "" {
			return errors.New("file outside root inventory")
		}
		key, err := rawKey(id)
		if err != nil {
			return err
		}
		if err = rootNames.add(key, false); err != nil {
			return err
		}
		if n.Inventory != "complete" {
			if n.Parts != nil || n.Inventory != "" && n.Inventory != "opaque" || n.MIME == "application/zip" && n.Inventory != "opaque" {
				return errors.New("invalid opaque or loose-file inventory")
			}
			continue
		}
		if n.MIME != "application/zip" || n.Parts == nil {
			return errors.New("invalid complete ZIP inventory")
		}
		if _, err = ids(n.Parts); err != nil {
			return err
		}
		paths := make(map[string]string, len(n.Parts))
		tree := nameTree{}
		for _, p := range n.Parts {
			child := r.graph[p.ID]
			if child.Class != "member" || child.Parent.ID != id {
				return errors.New("invalid reciprocal ZIP member")
			}
			if err = tree.add(child.Member, false); err != nil {
				return err
			}
			paths[child.Member] = p.ID
		}
		r.memberPaths[id] = paths
	}
	if files+members > maxFiles || files != len(roots) {
		return errors.New("file inventory too large or inconsistent")
	}
	for _, n := range r.graph {
		if n.Class == "member" && r.memberPaths[n.Parent.ID][n.Member] != n.ID {
			return errors.New("archive member absent from carrier")
		}
		if n.Class != "representation" {
			continue
		}
		parts, err := ids(n.Parts)
		if err != nil {
			return err
		}
		if n.Kind == "" || n.Name == "" || !parts[n.Entry.ID] || r.graph[n.About.ID].Class != "context" || n.About.ID == "./" || n.About.ID == descriptor || n.About.ID == profile {
			return errors.New("invalid representation or subject")
		}
		for id := range parts {
			if !isAsset(r.graph[id]) {
				return errors.New("representation contains non-asset")
			}
		}
		if n.Thumb.ID != "" && (!isAsset(r.graph[n.Thumb.ID]) || !strings.HasPrefix(r.graph[n.Thumb.ID].MIME, "image/")) {
			return errors.New("invalid thumbnail")
		}
		if n.Page.ID != "" {
			u, e := url.Parse(n.Page.ID)
			if e != nil || (u.Scheme != "https" && u.Scheme != "http") || u.Hostname() == "" || u.User != nil || !slices.Contains(r.graph[n.Page.ID].ExtraTypes, "WebPage") {
				return errors.New("invalid external viewing page")
			}
		}
	}
	return nil
}

func assetSize(n node) (int64, error) {
	size, err := strconv.ParseInt(n.Size, 10, 64)
	if err != nil || size < 0 || strconv.FormatInt(size, 10) != n.Size || !shaPattern.MatchString(n.SHA) {
		return 0, errors.New("invalid asset length or digest")
	}
	return size, nil
}

func (r record) readRepresentation(id string, output io.Writer) error {
	rep := r.graph[id]
	if rep.Class != "representation" {
		return errors.New("unknown representation")
	}
	pending := []string{rep.Entry.ID}
	seen := map[string]bool{rep.Entry.ID: true}
	groups := map[string][]node{}
	order := []string{}
	var selected []node
	for len(pending) > 0 {
		id := pending[0]
		pending = pending[1:]
		n := r.graph[id]
		if !isAsset(n) {
			return errors.New("unknown selected asset")
		}
		parent := id
		if n.Class == "member" {
			parent = n.Parent.ID
		}
		if _, ok := groups[parent]; !ok {
			order = append(order, parent)
		}
		groups[parent] = append(groups[parent], n)
		selected = append(selected, n)
		for _, d := range n.Requires {
			if !seen[d.ID] {
				seen[d.ID] = true
				pending = append(pending, d.ID)
			}
		}
	}
	var bytesRead int64
	for _, parent := range order {
		if err := r.verifyGroup(parent, groups[parent], &bytesRead); err != nil {
			return fmt.Errorf("%s: %w", parent, err)
		}
	}
	for _, n := range selected {
		if _, err := fmt.Fprintf(output, "%s  %q  %s bytes\n", n.SHA, n.Name, n.Size); err != nil {
			return err
		}
	}
	return nil
}

func main() {
	if len(os.Args) >= 6 && os.Args[1] == "collection" {
		if err := collectionCommand(os.Args[2:], os.Stdout); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) < 2 || len(os.Args) > 3 {
		fmt.Fprintln(os.Stderr, "usage: hdm-read DIRECTORY [REPRESENTATION-ID]")
		os.Exit(2)
	}
	r, err := openRecord(os.Args[1])
	if err == nil {
		if len(os.Args) == 3 {
			err = r.readRepresentation(os.Args[2], os.Stdout)
		} else {
			var selections []string
			for _, n := range r.graph {
				if n.Class == "representation" {
					selections = append(selections, n.ID)
				}
			}
			sort.Strings(selections)
			for _, s := range selections {
				fmt.Printf("%s\t%q\n", s, r.graph[s].Name)
			}
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
