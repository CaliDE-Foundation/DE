package main

import (
	"github.com/CaliDE-Foundation/DE/services/internal/settings"
	"testing"
)

func TestStylesUseValidSettings(t *testing.T) {
	for name, style := range styles {
		for key, text := range style {
			if _, err := settings.Parse(key, text); err != nil {
				t.Errorf("%s %s: %v", name, key, err)
			}
		}
	}
}
