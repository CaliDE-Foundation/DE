package main

import (
	"fmt"
	"sort"

	"github.com/CaliDE-Foundation/DE/services/internal/settings"
	"github.com/godbus/dbus/v5"
)

// Styles are starting points. Only these keys change, leaving personal
// shortcuts, favorites, wallpaper, and accessibility choices intact.
var styles = map[string]map[string]string{
	"gnome": {
		"dock-mode": "overview", "dock-position": "bottom", "panel-color": "black",
		"clock-position": "center", "corner-radius": "18", "tiling-mode": "off",
		"titlebar-buttons": "appmenu:close", "surface-color": "charcoal", "dock-color": "default", "dock-opacity": "0.82",
	},
	"kde": {
		"dock-mode": "always", "dock-position": "bottom", "dock-icon-size": "40",
		"panel-color": "surface", "clock-position": "right", "corner-radius": "10",
		"titlebar-buttons": "appmenu:minimize,maximize,close", "surface-color": "slate", "dock-color": "surface", "dock-opacity": "1",
	},
	"xfce": {
		"dock-mode": "always", "dock-position": "bottom", "dock-icon-size": "36",
		"panel-color": "black", "clock-position": "right", "corner-radius": "4",
		"animation-speed": "0.5", "titlebar-buttons": "appmenu:minimize,maximize,close", "dock-color": "surface", "dock-opacity": "1", "dock-spacing": "4", "dock-padding": "5",
	},
	"minimal": {
		"dock-mode": "autohide", "panel-opacity": "0.75", "clock-position": "right",
		"corner-radius": "8", "animation-speed": "0.5", "show-workspace-dots": "false", "dock-opacity": "0.6", "dock-spacing": "6",
	},
	"rice": {
		"accent-color": "purple", "surface-color": "plum", "panel-color": "surface",
		"panel-opacity": "0.82", "clock-position": "right", "show-workspace-dots": "false",
		"dock-mode": "always", "dock-position": "left", "dock-icon-size": "52",
		"dock-color": "accent", "dock-opacity": "0.72", "dock-radius": "26",
		"dock-padding": "14", "dock-spacing": "16", "dock-edge-gap": "20",
		"dock-indicator-color": "custom", "dock-indicator-custom": "#80ffea", "dock-show-apps": "false",
		"corner-radius": "24", "tiling-mode": "dwindle", "tiling-gap": "14",
		"tiling-outer-gap": "20", "titlebar-buttons": "close,minimize,maximize:appmenu",
		"open-animation": "slide", "close-animation": "fade",
	},
}

func styleCommand(args []string) {
	if len(args) != 1 {
		fail("usage: calictl style list|NAME")
	}
	if args[0] == "list" {
		fmt.Println("gnome\nkde\nxfce\nminimal\nrice")
		return
	}
	style, ok := styles[args[0]]
	if !ok {
		fail("unknown style %q (see calictl style list)", args[0])
	}
	obj := settingsd()
	if obj == nil {
		fail("Cali isn't running; start it and try again")
	}
	keys := make([]string, 0, len(style))
	for key := range style {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for _, key := range keys {
		value, err := settings.Parse(key, style[key])
		if err != nil {
			fail("invalid style setting: %v", err)
		}
		if err := obj.Call("org.calide.Settings.Set", 0, key, dbus.MakeVariant(value)).Err; err != nil {
			fail("%v", err)
		}
	}
	fmt.Printf("applied %s style (%d settings)\n", args[0], len(keys))
}
