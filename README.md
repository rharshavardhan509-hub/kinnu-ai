# KINNU AI — Advanced Personal AI

Kinnu is a local-first personal AI application with private accounts, persistent long-term memory, conversation history, knowledge refresh, document/image analysis, voice input, web research, optional onion-web research through a local Tor proxy, and image-generation integration.

## New memory system
- Up to 1000 remembered items by default.
- Memories have importance, category, source, and last-used time.
- Kinnu recalls memories relevant to the current question first.
- Kinnu can automatically extract durable preferences, goals, and project facts from conversations.
- It deliberately avoids storing passwords, API keys, OTPs, private keys, and similar secrets through automatic extraction.
- Users can view and delete memories.

## Security hardening
- Passwords use Argon2 via `pwdlib`.
- Per-user conversation/memory/file authorization checks are built in.
- JWT sessions expire.
- The default launcher binds only to `127.0.0.1` so Kinnu is not exposed to the LAN by default.
- Security response headers and a local request rate limiter are enabled.
- A local secret is generated on first startup instead of relying on a published JWT secret.

### Security reality
No software can honestly guarantee that it can "never be hacked forever." Kinnu is designed to reduce common attack surfaces and isolate user data, but OS security, updates, passwords, dependencies, and network configuration still matter.

## Start
Double-click `Start_Kinnu.bat` on Windows.

The first start installs Python packages and then opens Kinnu at `http://127.0.0.1:8000`.

## AI
Install Ollama separately and make sure a compatible chat model is available. Configure model names in `.env` when needed.

## Voice
The web UI uses browser speech recognition when supported. No audio is sent to Kinnu's server by that browser feature.

## Onion web
Optional onion support accepts explicitly supplied `.onion` URLs only when a local Tor SOCKS proxy is configured. Use it for lawful research and authorized security work.

## Branding
- KINNU AI logo assets are included in `app/static/logo.svg` and PWA icon PNGs under `app/static/icons/`.
- The browser app title, manifest, and install branding use KINNU AI.

## Verification
The packaged source passed Python compilation, JavaScript syntax checking, and a local API smoke test for health, signup, authentication, manifest, and logo serving.

## Cross-device app
The PWA is the main universal app. On supported browsers it can be installed to a phone, tablet, desktop, laptop, or Chromebook. The `android_wrapper` folder is a blueprint for creating a Play Store Android package after a secure HTTPS KINNU deployment URL is available.
