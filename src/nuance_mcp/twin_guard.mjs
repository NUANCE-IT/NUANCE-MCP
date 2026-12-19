// Copyright © 2026 by Northwestern University. All Rights Reserved.
// SPDX-License-Identifier: MIT
// Terms of use: See LICENSE and TERMS_OF_USE.md for permitted use, disclaimers, and limitations.
//
// Preloaded into each digital-twin server (node --import). The twin servers keep
// running after stdin closes, because their exhibit socket keeps Node alive, so
// a twin would outlive NUANCE-MCP if it crashed or was killed. This exits the
// twin when NUANCE-MCP is gone:
//   - stdin ends: NUANCE-MCP holds the write end of the twin's stdin, which
//     closes however NUANCE-MCP exits (even SIGKILL). The twin's MCP transport
//     reads stdin, so the 'end' event fires; listening for it reads nothing.
//   - fallback: the parent pid no longer exists (checked every second).
// process.ppid is cached by Node on first read, so it cannot detect reparenting.
const parent = process.ppid;
process.stdin.on("end", () => process.exit(0));
setInterval(() => {
  try {
    process.kill(parent, 0);
  } catch (err) {
    if (err.code !== "EPERM") process.exit(0);
  }
}, 1000).unref();
