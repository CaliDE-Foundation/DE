//! cali-compositor: the Cali session process.
//! It links libsookie (our Mutter fork) and drives cali-shell through its C ABI.

const std = @import("std");
const build_options = @import("build_options");

const shell = @cImport({
    @cInclude("cali_shell.h");
});

pub fn main() !u8 {
    // Zig 0.15: writers take their buffer from the caller and must be flushed.
    var stdout_buf: [256]u8 = undefined;
    var stdout_writer = std.fs.File.stdout().writer(&stdout_buf);
    const stdout = &stdout_writer.interface;
    const version = std.mem.span(shell.cali_shell_version());
    try stdout.print("cali-compositor 0.1.0 (shell {s})\n", .{version});
    try stdout.flush();

    const s = shell.cali_shell_new() orelse return error.ShellInitFailed;
    defer shell.cali_shell_free(s);

    if (!shell.cali_shell_start(s)) {
        std.log.err("cali-shell failed to start", .{});
        return 1;
    }

    if (build_options.with_sookie) {
        return @import("sookie.zig").run();
    } else {
        std.log.warn("built without Sookie (-Dsookie=false); no display server started", .{});
        return 0;
    }
}
