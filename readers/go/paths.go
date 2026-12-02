package main

import (
	_ "embed"
	"errors"
	"fmt"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

// Embedded Unicode facts permit equivalent-name checks on offline systems without a normalization library.
//
//go:embed ucd/path-equivalence.tsv
var unicodeTable string

type mapping struct {
	decomp, fold []rune
	combining    int
}

func hexRunes(field string) []rune {
	out := []rune{}
	for _, word := range strings.Fields(field) {
		n, err := strconv.ParseInt(word, 16, 32)
		if err != nil {
			panic(err)
		}
		out = append(out, rune(n))
	}
	return out
}

var characterMap = func() map[rune]mapping {
	table := make(map[rune]mapping)
	for _, line := range strings.Split(strings.TrimSuffix(unicodeTable, "\n"), "\n") {
		if strings.HasPrefix(line, "#") {
			continue
		}
		fields := strings.Split(line, "\t")
		code, err := strconv.ParseInt(fields[0], 16, 32)
		if err != nil {
			panic(err)
		}
		ccc, err := strconv.Atoi(fields[2])
		if err != nil {
			panic(err)
		}
		table[rune(code)] = mapping{hexRunes(fields[1]), hexRunes(fields[3]), ccc}
	}
	return table
}()

func decompose(in []rune) []rune {
	out := make([]rune, 0, len(in))
	for _, r := range in {
		switch {
		case r >= 0xac00 && r <= 0xd7a3: // Unicode Hangul decomposition, UAX #15.
			idx := r - 0xac00
			out = append(out, 0x1100+idx/588, 0x1161+(idx%588)/28)
			if tail := idx % 28; tail != 0 {
				out = append(out, 0x11a7+tail)
			}
		case len(characterMap[r].decomp) > 0:
			out = append(out, characterMap[r].decomp...)
		default:
			out = append(out, r)
		}
	}
	for i := 0; i < len(out); {
		if characterMap[out[i]].combining == 0 {
			i++
			continue
		}
		j := i + 1
		for j < len(out) && characterMap[out[j]].combining != 0 {
			j++
		}
		marks := out[i:j]
		sort.SliceStable(marks, func(i, j int) bool { return characterMap[marks[i]].combining < characterMap[marks[j]].combining })
		i = j
	}
	return out
}

func folded(s string) string {
	ascii := true
	for i := 0; i < len(s); i++ {
		if s[i] >= utf8.RuneSelf {
			ascii = false
			break
		}
	}
	if ascii {
		return strings.ToLower(s)
	}
	src := decompose([]rune(s))
	folded := make([]rune, 0, len(src))
	for _, r := range src {
		if f := characterMap[r].fold; len(f) != 0 {
			folded = append(folded, f...)
		} else {
			folded = append(folded, r)
		}
	}
	return string(decompose(folded))
}

func safePath(name string, root bool) error {
	if name == "" || len(name) > 4096 || !utf8.ValidString(name) || strings.ContainsRune(name, '\\') || strings.IndexFunc(name, unicode.IsControl) >= 0 {
		return fmt.Errorf("invalid path %q", name)
	}
	if len(name) > 1 && name[1] == ':' && ((name[0] >= 'A' && name[0] <= 'Z') || (name[0] >= 'a' && name[0] <= 'z')) {
		return errors.New("drive-prefixed locator")
	}
	parts := strings.Split(name, "/")
	if len(parts) > 128 || root && (len(parts) != 1 || folded(name) == descriptor) {
		return errors.New("invalid path for its scope")
	}
	for _, p := range parts {
		if p == "" || p == "." || p == ".." {
			return errors.New("unsafe path segment")
		}
	}
	return nil
}

func rawKey(id string) (string, error) {
	key, err := url.PathUnescape(id)
	if err != nil {
		return "", err
	}
	if err = safePath(key, true); err != nil {
		return "", err
	}
	const digits = "0123456789ABCDEF"
	var encoded strings.Builder
	for i := 0; i < len(key); i++ {
		v := key[i]
		if (v >= 'a' && v <= 'z') || (v >= 'A' && v <= 'Z') || (v >= '0' && v <= '9') || strings.IndexByte("-._~", v) >= 0 {
			encoded.WriteByte(v)
		} else {
			encoded.WriteByte('%')
			encoded.WriteByte(digits[v>>4])
			encoded.WriteByte(digits[v&15])
		}
	}
	if encoded.String() != id {
		return "", errors.New("noncanonical root file ID")
	}
	return key, nil
}

type nameTree struct {
	parts          map[string]*nameTree
	spelling       string
	file, explicit bool
}

func (t *nameTree) add(name string, directory bool) error {
	if err := safePath(name, false); err != nil {
		return err
	}
	cur := t
	for _, part := range strings.Split(name, "/") {
		if cur.file {
			return fmt.Errorf("file is also a parent: %q", name)
		}
		if cur.parts == nil {
			cur.parts = map[string]*nameTree{}
		}
		key := folded(part)
		next := cur.parts[key]
		if next == nil {
			next = &nameTree{spelling: part}
			cur.parts[key] = next
		} else if next.spelling != part {
			return fmt.Errorf("ambiguous case or Unicode spelling: %q", name)
		}
		cur = next
	}
	if cur.explicit || (!directory && len(cur.parts) > 0) {
		return fmt.Errorf("duplicate or conflicting path: %q", name)
	}
	cur.file = !directory
	cur.explicit = true
	return nil
}
