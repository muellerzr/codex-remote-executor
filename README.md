# Codex Remote Executor

Run Codex shell commands and Chromium in a per-chat Linux VM by default. An explicit “on this computer” turn selects the originating interactive session.

- **Interactive session (Computer A)** runs the ChatGPT app and owns the chat history, shared storage, and profile MCPs. Many Computer A machines can use the system.
- **Remote executor (Computer B)** is the single Linux/KVM host that runs the per-chat Cua VMs.

The current implementation is a single-Computer-A CLI pilot. It covers a native Codex executor, a UID-preserving shared mount, Chromium via MCP, an encrypted signed-in browser seed, and independent VM disks. The desktop integration, automatic per-turn VM checkpoints, and concurrent use by multiple Computer A machines are the next milestones.

## Start here

- [Install the CLI pilot](docs/setup.md)
- [Install the ChatGPT SSH desktop pilot](docs/desktop-pilot.md)
- [Architecture, verified results, and the next desktop test](docs/handoff.md)

Once installed, run this on Computer A:

```bash
~/.local/bin/codex-remote-chat my-chat
~/.local/bin/codex-remote-chat my-chat --profile work exec 'go open up Chrome'
```

A fresh worker ID creates a VM on Computer B and inherits the enrolled browser profile. Reusing an ID starts or reconnects to that worker and its writable disks. Codex threads still use normal Codex start and resume behavior. The launcher adds the guest browser MCP to the selected profile. Profile MCPs configured for local execution run on Computer A.

Runtime disks, browser sessions, keys, and transcripts live in private machine-local storage. Setup generates the keys and enrolls the browser locally.
