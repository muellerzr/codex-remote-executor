# Handoff

The project is paused after the CLI and App Server proofs. Resume with the stock desktop test.

## Agreed behavior

An **interactive session (Computer A)** is the computer running the ChatGPT app. There can be many. The **remote executor (Computer B)** is the single computer running the VMs. An ordinary prompt runs the shell and Chromium in the chat's VM on Computer B. “On this computer” routes that turn to the originating Computer A. A subsequent ordinary turn resumes the same VM. If Computer B is unavailable, report the failure and wait for direction.

Computer A should retain the chat history, shared files, and profile MCPs. Identify a VM by the originating Computer A and Codex thread ID. Computer B should serialize operations for that VM. Before a remote turn starts, fork or restore the VM and reconnect the tools. After the turn completes or is interrupted, save the RAM and disk, atomically publish the completed checkpoint, and release RAM. Keep the VM running if saving fails. A follow-up arriving during a save waits.

## Pilot evidence

| Check | Result |
| --- | --- |
| Native shell and shared files | Stock Codex ran a native hostname command in the guest, edited a file on the share, and created a file with UID/GID 1000:1000 and mode 0664. The Computer A control file matched. |
| Chromium | Chromium and the official ChatGPT extension were installed in the Cua VM. The exact prompt “go open up Chrome” opened a guest tab using Playwright MCP. |
| Signed-in seed | Two fresh VMs inherited the ChatGPT login and retained independent writes. One kept its login and private disk changes after a cold restart. |
| Calling profile | Two CLI profiles reached their own test MCPs on Computer A. The shared browser MCP and native shell reached the selected guest. |
| Per-turn target | One ephemeral App Server chat ran **Computer B → Computer A → Computer B** using explicit environment selection on all three turns. |
| Computer A sandbox | The pilot's restricted local shell failed at bubblewrap loopback setup. The harmless native hostname test passed with full access for that local turn only. Restricted local execution remains a desktop milestone. |

## Resume sequence

1. Select the first actual Computer A. Try a dedicated stock ChatGPT desktop SSH project and verify that its app-server startup can pass through a small routing shim. The desktop exposes an SSH host and project choice. The App Server exposes experimental `environment/add` and `turn/start.environments`. Verify the stock desktop path before wiring the lifecycle. If the desktop cannot carry this routing, use a thin App Server client as the fallback.
2. Repeat the three-turn probe in one desktop chat with a restricted local sandbox. Select the target on every turn. App Server's environment selection persists across turns when omitted.
3. Add automatic disk and RAM checkpointing on Computer B. Test two different Computer A machines concurrently, including a follow-up arriving mid-save, an interruption, checkpoint failure, and independent browser state.
4. Verify desktop-only connectors and the official signed-in `@Chrome` flow if needed. The CLI pilot uses Playwright MCP for guest Chromium. 1Password setup is deferred.

[Codex App Server](https://developers.openai.com/codex/app-server) · [Desktop remote connections](https://learn.chatgpt.com/docs/remote-connections) · [Per-turn selection in the tested Codex release](https://github.com/openai/codex/blob/rust-v0.155.1/codex-rs/app-server-protocol/src/protocol/v2/turn.rs#L181-L188)
