# Install the CLI pilot

These steps bootstrap a fresh Computer A and Computer B. The source files in this repo were packaged from the running pilot. The clean install sequence still needs an end-to-end test.

## Prerequisites

- **Computer A** needs Linux, an authenticated stock Codex CLI, Python 3.11 or later, OpenSSH, a systemd user manager, and Docker. This pilot expects UID/GID `1000:1000` and a home path using letters, digits, underscores, slashes, or hyphens.
- **Computer B** needs an x86-64 Linux host with GNU tools, Python 3, Docker, OpenSSL, and working KVM. The setup pulls the pinned Cua disk image and builds a QEMU helper image.
- Put the same repository checkout on both computers. Configure a trusted SSH alias on Computer A for Computer B. For example:

```ssh-config
Host computer-b
    HostName executor.example.internal
    User your-computer-b-user
    Port 22
```

The SSH server on Computer B needs loopback TCP forwarding. The pilot uses fixed loopback ports 39422, 39424, 39425, and 39426 for enrollment. Workers get their own dynamic port groups on Computer B and an independently selected local executor port on Computer A.

## Enroll the browser

1. On Computer A, run `./computer-a/setup` from the checkout. It installs the launcher and profile, generates local keys, starts the chrooted scratch SFTP service, and opens the enrollment tunnel.
2. From Computer A, copy the generated **public** admin key to Computer B.

   ```bash
   scp ~/.local/state/codex-vm-routing/admin.pub computer-b:codex-routing-admin.pub
   printf '%s\n' "$HOME/codex-vm-routing-scratch"
   ```

3. On Computer B, run the following from its checkout, using the absolute scratch path printed by Computer A.

   ```bash
   ./computer-b/setup "$HOME/codex-routing-admin.pub" /home/alice/codex-vm-routing-scratch
   ```

4. Once the enrollment guest has booted, run `./computer-a/setup-guest` on Computer A. It installs the matching Codex executor, browser MCP dependencies, browser extension policy, and guest systemd services. It expects the stock standalone package at `~/.codex/packages/standalone/current`. Set `CODEX_STANDALONE_PACKAGE` to use a matching standalone package elsewhere.
5. In a terminal on Computer A, run `~/.local/bin/browser-enrollment-viewer` and open the private loopback URL it prints. Sign in to ChatGPT inside the guest's Chromium. If viewing from another computer, first forward the viewer to that computer with `ssh -L 39426:127.0.0.1:39426 computer-a-ssh-alias '~/.local/bin/browser-enrollment-viewer'`.
6. Run `~/.local/bin/seal-browser-seed` on Computer A. This verifies the ChatGPT session, closes Chromium, removes its hostname-specific singleton links, shuts down the enrollment guest, and publishes an encrypted read-only seed on Computer B. The enrollment guest then restarts. Existing workers keep their original seed and their own writable profile.

## Run a pilot chat

From Computer A:

```bash
~/.local/bin/codex-remote-chat demo exec 'Use your native shell to run hostname. Then open Chromium.'
```

Shell and browser should both resolve to the guest. Test the shared mount with a file created from the guest and compare numeric UID, GID, and mode on Computer A. The guest uses umask `0002` for its shared-file writes.

For launcher troubleshooting, Computer B stores scripts, disks, serial logs, and the current seed pointer at `~/.local/state/codex-vm-routing`. Computer A keeps its local keys, worker host keys, and per-worker tunnel metadata at the same relative path under its own home. To stop a CLI pilot worker, send `sudo systemctl poweroff` to that guest using `worker-ssh` with its ID and SSH port. This preserves its disk state. RAM checkpointing between turns is pending.

When ChatGPT expires the seed's login, sign in again in the enrollment guest and run the sealing command again. The selected generation is updated atomically for new workers.
