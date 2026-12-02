package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"image/color"
	"image/png"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

func collectionPath(name string) string {
	return filepath.Join("..", "..", "examples", "collections", name)
}

func sumHex(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func TestCatalogueIdentity(t *testing.T) {
	r, err := openRecord(collectionPath("catalogue"))
	if err != nil {
		t.Fatal(err)
	}
	cases := []struct {
		namespace, id, label string
		line                 int64
	}{
		{"records", "A", "Handbell", 1},
		{"records", "A ", "Handbell case", 2},
		{"records", "a", "Rehearsal ledger", 3},
		{"records", "العود", "Lute", 4},
		{"records", "笙", "Mouth organ", 5},
		{"evidence", "A", "Synthetic teaching entry.", 1},
	}
	for _, c := range cases {
		var out bytes.Buffer
		receipt, err := r.collection("records.jsonl.gz", "urn:example:catalogue:"+c.namespace, c.id, &out)
		if err != nil {
			t.Fatal(err)
		}
		var obj struct {
			Profile     struct{ ID string }
			Label       string
			Source      map[string]string `json:"source/key"`
			Observation string
		}
		if err := json.Unmarshal(out.Bytes(), &obj); err != nil {
			t.Fatal(err)
		}
		if c.namespace == "records" && (obj.Profile.ID != c.id || obj.Label != c.label) ||
			c.namespace == "evidence" && (obj.Source["~id"] != c.id || obj.Observation != c.label) {
			t.Fatalf("wrong record for %q: %s", c.id, out.String())
		}
		if out.Bytes()[out.Len()-1] != '\n' || receipt["line"] != c.line || receipt["rows"] != 6 || receipt["selectedSha256"] != sumHex(out.Bytes()) {
			t.Fatal("wrong selected line receipt", receipt)
		}
		if c.namespace == "records" && receipt["memberSha256"] == receipt["selectedSha256"] {
			t.Fatal("member and line fixity were conflated")
		}
	}
}

func TestSharedTileIdentity(t *testing.T) {
	r, err := openRecord(collectionPath("scan-series"))
	if err != nil {
		t.Fatal(err)
	}
	cases := []struct {
		site, id string
		mark     uint8
	}{
		{"coast", "L02/東:0,1", 45}, {"coast", "L02/غرب:1,0", 64},
		{"north", "L02/東:0,1", 85}, {"north", "L02/É:0,0", 114}, {"north", "L02/E\u0301:0,0", 142},
	}
	for _, c := range cases {
		var out bytes.Buffer
		receipt, err := r.collection("tiles.jsonl", "urn:example:survey:"+c.site, c.id, &out)
		if err != nil {
			t.Fatal(err)
		}
		tile, err := png.Decode(&out)
		if err != nil {
			t.Fatal(err)
		}
		mark := color.NRGBAModel.Convert(tile.At(0, 0)).(color.NRGBA)
		if tile.Bounds().Dx() != 8 || tile.Bounds().Dy() != 8 || mark.R != c.mark || mark.G != c.mark || mark.B != 0 || mark.A != 255 {
			t.Fatalf("unexpected calibration tile %s %q", c.site, c.id)
		}
		if receipt["memberSha256"] != receipt["selectedSha256"] || receipt["rows"] != 5 || receipt["line"] != nil {
			t.Fatal("whole-file receipt differs", receipt)
		}
	}
}

func TestLocatorGrammar(t *testing.T) {
	row := `{"namespace":"urn:xx:y","id":"😀","carrier":"a.zip","member":"b","memberBytes":"100","memberSha256":"` + strings.Repeat("a", 64) + `"`
	selector := `,"selector":{"line":1,"pointer":"/x~0y~1z","bytes":"2","sha256":"` + strings.Repeat("b", 64) + `"}`
	for _, valid := range []string{row + "}", strings.Replace(row, "😀", `\ud83d\ude00`, 1) + selector + "}"} {
		parsed, err := parseLocator([]byte(valid + "\n"))
		if err != nil || parsed.ID != "😀" {
			t.Fatal(parsed, err)
		}
	}
	for name, invalid := range map[string]string{
		"unknown": row + `,"extra":null}`, "duplicate": row + `,"id":"b"}`, "missing": strings.Replace(row, `"id":`, `"ID":`, 1) + "}",
		"CRLF": row + "}\r\n", "blank": "\n", "array": "[]", "trailing": row + "} 0", "UTF8": strings.Replace(row, "😀", string([]byte{0xc3}), 1) + "}",
		"surrogate": strings.Replace(row, "😀", `\ud800`, 1) + "}", "namespace": strings.Replace(row, "urn:xx:y", "https://user@example.org", 1) + "}",
		"escape": strings.Replace(row, "urn:xx:y", "urn:xx:%Q0", 1) + "}", "leading zero": strings.Replace(row, `"100"`, `"0100"`, 1) + "}",
		"size overflow": strings.Replace(row, "100", "18446744073709551616", 1) + "}", "unsafe member": strings.Replace(row, `"b"`, `"../b"`, 1) + "}",
		"zero line": row + strings.Replace(selector, "line\":1", "line\":0", 1) + "}", "unsafe line": row + strings.Replace(selector, "line\":1", "line\":9007199254740992", 1) + "}",
		"pointer": row + strings.Replace(selector, "~0", "~9", 1) + "}", "line length": row + strings.Replace(selector, `"2"`, `"101"`, 1) + "}",
	} {
		t.Run(name, func(t *testing.T) {
			if _, err := parseLocator([]byte(invalid)); err == nil {
				t.Fatal("accepted invalid locator")
			}
		})
	}
	for name, input := range map[string]string{"unterminated": "1234", "too long": "1234\n"} {
		t.Run(name, func(t *testing.T) {
			if _, err := nextLine(bufio.NewReader(strings.NewReader(input)), 4); err == nil {
				t.Fatal("accepted invalid framing")
			}
		})
	}
	obj := map[string]any{"items": []any{map[string]any{"a/b~c": "A"}}}
	if v, ok := pointerString(obj, "/items/0/a~1b~0c"); !ok || v != "A" {
		t.Fatal(v, ok)
	}
	for _, bad := range []string{"/items/00/a~1b~0c", "/items/-", "/items/0", "/etc"} {
		if _, ok := pointerString(obj, bad); ok {
			t.Fatal(bad)
		}
	}
}

// Re-sign deliberate test mutations so failures exercise semantic checks
// after the reader has successfully verified the stored index bytes.
func TestCollectionRejectedAfterFixity(t *testing.T) {
	src := collectionPath("scan-series")
	original, err := os.ReadFile(filepath.Join(src, "tiles.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	for _, mode := range []string{"duplicate suffix", "unknown carrier", "complete conflict", "selected member digest", "missing physical member", "stale index digest", "stale carrier digest"} {
		t.Run(mode, func(t *testing.T) {
			lines := bytes.Split(bytes.TrimSuffix(original, []byte("\n")), []byte("\n"))
			var row map[string]any
			i := len(lines) - 1
			if mode == "complete conflict" {
				i = 0
			}
			if err := json.Unmarshal(lines[i], &row); err != nil {
				t.Fatal(err)
			}
			switch mode {
			case "duplicate suffix":
				lines = append(lines, lines[i])
			case "unknown carrier":
				row["carrier"] = "unlisted.zip"
			case "complete conflict", "selected member digest":
				row["memberSha256"] = strings.Repeat("1", 64)
			case "missing physical member":
				row["member"] = "none.png"
			}
			lines[i], err = json.Marshal(row)
			if err != nil {
				t.Fatal(err)
			}
			wire := append(bytes.Join(lines, []byte("\n")), '\n')
			dir := t.TempDir()
			entries, err := os.ReadDir(src)
			if err != nil {
				t.Fatal(err)
			}
			for _, f := range entries {
				b, err := os.ReadFile(filepath.Join(src, f.Name()))
				if err != nil {
					t.Fatal(err)
				}
				switch f.Name() {
				case "tiles.jsonl":
					b = wire
				case descriptor:
					var d map[string]any
					if err = json.Unmarshal(b, &d); err != nil {
						t.Fatal(err)
					}
					n := described(d, "tiles.jsonl")
					n["sha256"] = sumHex(wire)
					n["contentSize"] = strconv.Itoa(len(wire))
					if mode == "stale index digest" {
						n["sha256"] = strings.Repeat("1", 64)
					}
					b, err = json.Marshal(d)
					if err != nil {
						t.Fatal(err)
					}
				case "north #2.zip":
					if mode == "stale carrier digest" {
						b[0] ^= 1
					}
				}
				if err := os.WriteFile(filepath.Join(dir, f.Name()), b, 0600); err != nil {
					t.Fatal(err)
				}
			}
			query := []string{dir, "tiles.jsonl", "urn:example:survey:north", "L02/東:0,1"}
			if mode == "duplicate suffix" || mode == "unknown carrier" {
				query[2] = "urn:example:survey:coast"
				query[3] = "L02/غرب:1,0"
			}
			parent := t.TempDir()
			var out bytes.Buffer
			if err := collectionCommand(append(query, "--output", filepath.Join(parent, "item")), &out); err == nil || out.Len() != 0 {
				t.Fatal("mutation produced a receipt")
			}
			files, err := os.ReadDir(parent)
			if err != nil || len(files) != 0 {
				t.Fatal("partial output", files, err)
			}
		})
	}
}

func TestSelectedBlockIntegrity(t *testing.T) {
	first := []byte("{\"id\":\"A\"}\n")
	for name, tail := range map[string]string{"non-object": "null\n", "duplicate": "{\"k\":0,\"k\":1}\n", "unterminated": "{}", "CRLF": "{}\r\n", "wrong line": "{}\n", "wrong ID": "{}\n", "wrong fixity": "{}\n", "wrong block fixity": "{}\n", "expected": "{}\n"} {
		t.Run(name, func(t *testing.T) {
			raw := append(bytes.Clone(first), []byte(tail)...)
			var bundle bytes.Buffer
			zw := zip.NewWriter(&bundle)
			f, err := zw.Create("b")
			if err != nil {
				t.Fatal(err)
			}
			if _, err = f.Write(raw); err != nil {
				t.Fatal(err)
			}
			if err = zw.Close(); err != nil {
				t.Fatal(err)
			}
			z, err := zip.NewReader(bytes.NewReader(bundle.Bytes()), int64(bundle.Len()))
			if err != nil {
				t.Fatal(err)
			}
			s := &lineSelector{1, "/id", strconv.Itoa(len(first)), sumHex(first)}
			r := locator{ID: "A", Member: "b", MemberBytes: strconv.Itoa(len(raw)), MemberSHA256: sumHex(raw), Selector: s}
			switch name {
			case "wrong line":
				s.Line = 3
			case "wrong ID":
				r.ID = "a"
			case "wrong fixity":
				s.SHA256 = strings.Repeat("e", 64)
			case "wrong block fixity":
				r.MemberSHA256 = strings.Repeat("e", 64)
			}
			var used int64
			err = readSelected(r, z.File[0], int64(bundle.Len()), io.Discard, &used)
			if (err == nil) != (name == "expected") {
				t.Fatal(err)
			}
		})
	}
}

func TestExportExclusive(t *testing.T) {
	args := []string{collectionPath("catalogue"), "records.jsonl.gz", "urn:example:catalogue:records", "A "}
	path := filepath.Join(t.TempDir(), "entry")
	if err := collectionCommand(append(args, "--output", path), io.Discard); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(path)
	if err != nil || string(raw) != "{\"profile\":{\"id\":\"A \"},\"label\":\"Handbell case\"}\n" {
		t.Fatal(string(raw), err)
	}
	for _, dest := range []string{path, filepath.Join(args[0], "records.jsonl.gz")} {
		if err := collectionCommand(append(args, "--output", dest), io.Discard); err == nil {
			t.Fatal("overwrote output", dest)
		}
	}
	args[3] = " A"
	if err := collectionCommand(args, io.Discard); err == nil {
		t.Fatal("unlisted ID matched")
	}
}

func TestCollectionNamespaces(t *testing.T) {
	for _, name := range []string{"urn:example:catalogue:records", "urn:aa:test", "urn:A0:one%20two", "https://museum.example/سام", "https://museum.example:1/", "https://[::1]:65535/ns"} {
		if !validNamespace(name) {
			t.Fatalf("rejected namespace %q", name)
		}
	}
	for _, name := range []string{"urn:x:y", "urn:-a:y", "urn:a-:y", "urn:" + strings.Repeat("a", 33) + ":x", "urn:short:", "urn:aa:bad%2Q", "urn:aa:a\tb",
		"https://u@museum.example/", "https://:443/x", "https://museum.example:", "https://museum.example:65536", "https://museum.example:0", "https://museum.example:abc",
		"https://ex%C3%A9.example/", "https://[fe80::1%25lo0]/", "https://[v1.a]/", "https://[museum]:443/", "https://::1/", "https://[::1", "https://museum.example/has space"} {
		if validNamespace(name) {
			t.Fatalf("accepted namespace %q", name)
		}
	}
}

func TestCollectionCarrierBindings(t *testing.T) {
	r, err := openRecord(collectionPath("catalogue"))
	if err != nil {
		t.Fatal(err)
	}
	const index = "records.jsonl.gz"
	valid := r.graph[index]
	for name, refs := range map[string]string{
		"missing": "null", "not an array": `{"@id":"catalogue%20blocks.zip"}`, "repeated": `[{"@id":"catalogue%20blocks.zip"},{"@id":"catalogue%20blocks.zip"}]`,
		"unknown": `[{"@id":"other.zip"}]`, "not a carrier": `[{"@id":"records.jsonl.gz"}]`, "noncanonical": `[{"@id":"catalogue blocks.zip"}]`,
	} {
		t.Run(name, func(t *testing.T) {
			n := valid
			n.CollectionCarriers = json.RawMessage(refs)
			r.graph[index] = n
			if _, err := r.collectionBinding(index); err == nil {
				t.Fatal("accepted invalid carrier binding")
			}
		})
	}
	n := valid
	n.CollectionCarriers = json.RawMessage("[]")
	r.graph[index] = n
	if c, err := r.collectionBinding(index); err != nil || len(c.carriers) != 0 {
		t.Fatal("empty carrier set rejected", err)
	}
	n.CollectionProfile = json.RawMessage(`{"@id":"https://example.org/other"}`)
	r.graph[index] = n
	if _, err := r.collectionBinding(index); err == nil {
		t.Fatal("consumed unknown index convention")
	}
}

type nopWriteCloser struct{ io.Writer }

func (nopWriteCloser) Close() error { return nil }

func TestUnsupportedUnselectedCompression(t *testing.T) {
	f, err := os.CreateTemp(t.TempDir(), "carrier")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	w := zip.NewWriter(f)
	w.RegisterCompressor(93, func(dest io.Writer) (io.WriteCloser, error) { return nopWriteCloser{dest}, nil })
	for _, h := range []*zip.FileHeader{{Name: "selected", Method: zip.Store}, {Name: "neighbour", Method: 93}} {
		entry, err := w.CreateHeader(h)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = io.WriteString(entry, "data"); err != nil {
			t.Fatal(err)
		}
	}
	if err = w.Close(); err != nil {
		t.Fatal(err)
	}
	info, err := f.Stat()
	if err != nil {
		t.Fatal(err)
	}
	r := record{}
	if _, err := r.zipEntries(f, info.Size(), node{fileProperties: fileProperties{Inventory: "opaque"}}); err == nil {
		t.Fatal("accepted unsupported codec in touched carrier")
	}
}
