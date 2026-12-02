package main

import (
	"archive/zip"
	"bytes"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestVessel(t *testing.T) {
	r, err := openRecord(filepath.Join("..", "..", "examples", "vessel"))
	if err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := r.readRepresentation("#source-view", &out); err != nil {
		t.Fatal(err)
	}
	if len(strings.Split(strings.TrimSpace(out.String()), "\n")) != 3 {
		t.Fatal(out.String())
	}
	n := r.graph["#clay"]
	n.SHA = strings.Repeat("0", 64)
	r.graph[n.ID] = n
	if err := r.readRepresentation("#source-view", io.Discard); err == nil {
		t.Fatal("altered member digest should fail")
	}
}

func TestExampleRepresentations(t *testing.T) {
	cases := map[string]map[string]int{
		"empty":                   {},
		"vessel":                  {"#source-view": 3},
		"folios":                  {"#north-reading": 1, "#south-reading": 1},
		"performance":             {"#take-A": 0, "#take-B": 0},
		"survey":                  {"#points": 2},
		"collections/catalogue":   {"#catalogue-view": 1},
		"collections/scan-series": {"#scan-view": 1},
		"media/roll-disc":         {"#disc-surface": 1, "#roll-surface": 1, "#roll-reading": 1},
		"media/acoustics":         {"#side": 1, "#image": 1, "#label": 1, "#response": 2, "#speech": 1, "#transcription": 1},
		"media/model-graphs":      {"#fine-surface": 2, "#coarse-surface": 2, "#crm-jsonld": 1, "#crm-turtle": 1, "#edm-turtle": 1},
	}
	for name, selections := range cases {
		t.Run(name, func(t *testing.T) {
			r, e := openRecord(filepath.Join("..", "..", "examples", name))
			if e != nil {
				t.Fatal(e)
			}
			count := 0
			for id, n := range r.graph {
				if n.Class != "representation" {
					continue
				}
				count++
				want, ok := selections[id]
				if !ok {
					t.Fatalf("unexpected view %s", id)
				}
				var out bytes.Buffer
				if e := r.readRepresentation(id, &out); e != nil {
					t.Fatal(e)
				}
				lines := strings.Count(out.String(), "\n")
				if lines < 1 || want > 0 && lines != want {
					t.Fatalf("%s: %d selected assets", id, lines)
				}
			}
			if count != len(selections) {
				t.Fatal("wrong view count")
			}
		})
	}
}

func TestPortableLocators(t *testing.T) {
	for _, pair := range [][2]string{{"É", "e\u0301"}, {"Å", "A\u030a"}, {"Straße", "STRASSE"}, {"각", "\u1100\u1161\u11a8"}, {"ΐ", "ι\u0308\u0301"}} {
		tree := nameTree{}
		if e := tree.add(pair[0]+"/a", false); e != nil {
			t.Fatal(e)
		}
		if e := tree.add(pair[1]+"/b", false); e == nil {
			t.Fatalf("accepted aliases %q / %q", pair[0], pair[1])
		}
	}
	for _, bad := range []string{"a%2fb", "A+%20b", "%41.zip", "..", "A%5CB", "x%00", "ro-crate-metadata.json"} {
		if _, e := rawKey(bad); e == nil {
			t.Fatalf("accepted %q", bad)
		}
	}
	for id, want := range map[string]string{"A%252B.zip": "A%2B.zip", "U%3A1.txt": "", "this%3Ascan.txt": "this:scan.txt", "%C3%A9%20%2B.zip": "é +.zip"} {
		got, e := rawKey(id)
		if want == "" {
			if e == nil {
				t.Fatal(id)
			}
			continue
		}
		if e != nil || got != want {
			t.Fatal(id, got, e)
		}
	}
}

func rewriteDescriptor(t *testing.T, mutate func(map[string]any)) string {
	t.Helper()
	dir := t.TempDir()
	src := filepath.Join("..", "..", "examples", "vessel")
	inputs, e := os.ReadDir(src)
	if e != nil {
		t.Fatal(e)
	}
	for _, p := range inputs {
		raw, e := os.ReadFile(filepath.Join(src, p.Name()))
		if e != nil {
			t.Fatal(e)
		}
		if p.Name() == descriptor {
			var d map[string]any
			if e = json.Unmarshal(raw, &d); e != nil {
				t.Fatal(e)
			}
			mutate(d)
			raw, e = json.Marshal(d)
			if e != nil {
				t.Fatal(e)
			}
		}
		if e = os.WriteFile(filepath.Join(dir, p.Name()), raw, 0600); e != nil {
			t.Fatal(e)
		}
	}
	return dir
}

func described(d map[string]any, id string) map[string]any {
	for _, v := range d["@graph"].([]any) {
		n := v.(map[string]any)
		if n["@id"] == id {
			return n
		}
	}
	return nil
}

func TestUnsafeOrIncompleteGraphs(t *testing.T) {
	cases := map[string]func(map[string]any){
		"foreign context":              func(d map[string]any) { d["@context"] = []any{"https://example.org/foreign"} },
		"unknown descriptor type":      func(d map[string]any) { described(d, descriptor)["@type"] = "Thing" },
		"selection references subject": func(d map[string]any) { described(d, "#source-view")["mainEntity"] = map[string]any{"@id": "#vessel"} },
		"missing carrier membership":   func(d map[string]any) { described(d, "terracotta-vessel.zip")["hasPart"] = []any{} },
		"container is opaque":          func(d map[string]any) { described(d, "terracotta-vessel.zip")["hdm:inventory"] = "opaque" },
		"escaping member":              func(d map[string]any) { described(d, "#clay")["hdm:memberPath"] = "../clay.png" },
		"dependency is a representation": func(d map[string]any) {
			described(d, "#clay")["dct:requires"] = []any{map[string]any{"@id": "#source-view"}}
		},
		"malformed size": func(d map[string]any) { described(d, "#clay")["contentSize"] = "024022" },
	}
	for name, modify := range cases {
		t.Run(name, func(t *testing.T) {
			if _, e := openRecord(rewriteDescriptor(t, modify)); e == nil {
				t.Fatal("accepted invalid graph")
			}
		})
	}
}

func TestCarrierAndSecondaryHash(t *testing.T) {
	for name, mod := range map[string]func(map[string]any){"outer ZIP SHA": func(d map[string]any) { described(d, "terracotta-vessel.zip")["sha256"] = strings.Repeat("0", 64) }, "member MD5": func(d map[string]any) {
		described(d, "#clay")["hdm:hashes"] = []any{map[string]any{"hdm:algorithm": "md5", "hdm:value": strings.Repeat("0", 32)}}
	}} {
		t.Run(name, func(t *testing.T) {
			r, e := openRecord(rewriteDescriptor(t, mod))
			if e != nil {
				t.Fatal(e)
			}
			var out bytes.Buffer
			if e = r.readRepresentation("#source-view", &out); e == nil || out.Len() != 0 {
				t.Fatal("unverified selection was printed", e)
			}
		})
	}
}

func TestLegacyZipEncoding(t *testing.T) {
	f := zip.File{FileHeader: zip.FileHeader{Name: "caf\x82.jpg"}}
	if zipName(&f) != "café.jpg" {
		t.Fatal(zipName(&f))
	}
	f.Name = "café.jpg"
	f.Flags = 0x800
	if zipName(&f) != "café.jpg" {
		t.Fatal("bad UTF-8 handling")
	}
}

func TestExtraContextualMetadata(t *testing.T) {
	dir := rewriteDescriptor(t, func(d map[string]any) {
		described(d, "#vessel")["name"] = []any{"Terracotta Vessel", "Keramikgefäß"}
		described(d, "terracotta-vessel.png")["about"] = []any{map[string]any{"@id": "#vessel"}}
	})
	r, e := openRecord(dir)
	if e != nil {
		t.Fatal(e)
	}
	if e = r.readRepresentation("#source-view", io.Discard); e != nil {
		t.Fatal(e)
	}
}
