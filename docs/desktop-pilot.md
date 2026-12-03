# ChatGPT SSH desktop pilot

The desktop routing pilot runs on an interactive session machine (Computer A) with SSH access to an already-enrolled remote executor (Computer B). Computer A keeps the existing Codex App Server, chat store, and profile MCPs. Computer B runs the native executor and Chromium inside a signed-in per-chat VM.

## Install on Computer A

Use the `computer-b` SSH alias described in [CLI setup](setup.md). The two private IPv4 addresses are those visible between Computer B and Computer A.

```bash
./computer-a/desktop/register COMPUTER_A_PRIVATE_IPV4 COMPUTER_B_PRIVATE_IPV4
./computer-a/desktop/install-proxy
```

Registration starts an SFTP service with per-Computer-A keys and a chroot limited to `~/codex-vm-routing-scratch`. It listens on Computer A's private address at port 39434. The source address must match Computer B. The signed-in seed on Computer B must belong to the account using this pilot.

The installer wraps the stock `codex app-server proxy` command on Computer A. The wrapper speaks WebSocket over the SSH byte stream and forwards messages to the existing App Server Unix socket. Other Codex commands delegate to the original binary. The pilot expects the Codex binary and control socket at the stock standalone paths. Reconnect Computer A in ChatGPT so that the app opens a new SSH proxy process.

Opening a new chat can reuse an SSH proxy that was already running at install time. If an ordinary hostname test returns Computer A, compare the running proxy's start time to the wrapper's install time. The new proxy is a Python process running `desktop-proxy.py`. Close the verified stale stock proxy once the connection has no other work in progress, then confirm the desktop opens the new proxy. Keep the shared Codex App Server running.

## Try a new chat

1. Send “Run hostname with your native shell.”
2. Send “On this computer, run hostname with your native shell.”
3. Repeat the first message. The first and third turns should report the same guest on Computer B. The middle should report the interactive session host.
4. Send “Go open up Chrome.” The guest Chromium should open a tab through the browser MCP.

The routing default applies to ChatGPT's new SSH proxy connections on the installed account. In this pilot, guest work uses the dedicated scratch share. Projects outside that share use the guest scratch working directory. Local turns use the originating Computer A working directory.

Workers are ready for disk-backed reuse. Automatic turn-end checkpointing and reclaim, broader project mounts, and multiple interactive session machines have not been verified. The setup was exercised using the real App Server socket, the SSH proxy's WebSocket transport, and the existing Computer B seed. The actual ChatGPT desktop canary is the next check.

To uninstall the SSH wrapper, restore the original symlink with:

```bash
mv -T ~/.local/bin/codex.remote-executor-original ~/.local/bin/codex
```

Reconnect afterward so ChatGPT opens a new SSH proxy process.
