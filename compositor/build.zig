const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});

    // Built by `cargo build --release` at the repo root (see Makefile).
    const shell_lib = b.option(
        []const u8,
        "shell-lib",
        "Path to libcali_shell.a",
    ) orelse "../target/release/libcali_shell.a";

    // Link and start Sookie. Needs libsookie-52 (see `make compositor-sookie`).
    const with_sookie = b.option(bool, "sookie", "Link against libsookie") orelse false;

    // Zig 0.15: an executable's source, target and link settings live on its
    // root module.
    const mod = b.createModule(.{
        .root_source_file = b.path("src/main.zig"),
        .target = target,
        .optimize = optimize,
        .link_libc = true,
    });
    const exe = b.addExecutable(.{
        .name = "cali-compositor",
        .root_module = mod,
    });

    const opts = b.addOptions();
    opts.addOption(bool, "with_sookie", with_sookie);
    mod.addOptions("build_options", opts);

    mod.addIncludePath(b.path("../shell/include"));
    mod.addObjectFile(.{ .cwd_relative = shell_lib });
    // Runtime dependencies of a Rust staticlib.
    mod.linkSystemLibrary("pthread", .{});
    mod.linkSystemLibrary("dl", .{});
    mod.linkSystemLibrary("m", .{});
    mod.linkSystemLibrary("gcc_s", .{}); // unwinder used by Rust std

    if (with_sookie) {
        // Found through pkg-config (libsookie-52.pc). Run `make sookie-fetch`
        // to get a prebuilt Sookie, or install one system-wide.
        if (b.option([]const u8, "sookie-lib-dir", "Runtime library directory for a native Sookie build")) |lib_dir| {
            mod.addRPath(.{ .cwd_relative = lib_dir });
        }
        mod.linkSystemLibrary("libsookie-52", .{ .use_pkg_config = .force });
        mod.linkSystemLibrary("atk-bridge-2.0", .{ .use_pkg_config = .force });
        mod.linkSystemLibrary("gdk-pixbuf-2.0", .{ .use_pkg_config = .force });
        // Sookie's public Clutter/Cogl headers include these, but its .pc
        // lists them only as Requires.private, so pkg-config --cflags for
        // libsookie-52 alone leaves out their include paths (pango/pango.h).
        for ([_][]const u8{
            "sookie-clutter-52",
            "sookie-cogl-52",
            "sookie-mtk-52",
            "pangocairo",
            "graphene-gobject-1.0",
            "atk",
            "xkbcommon",
            "gio-unix-2.0",
        }) |lib| mod.linkSystemLibrary(lib, .{ .use_pkg_config = .force });
    }

    b.installArtifact(exe);

    const run = b.addRunArtifact(exe);
    if (b.args) |args| run.addArgs(args);
    b.step("run", "Run cali-compositor").dependOn(&run.step);
}
