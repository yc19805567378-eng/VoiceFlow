# Contributing

VoiceFlow is a personal-use project shared as-is. The maintainer has limited volunteer time. There is no support SLA, custom-development service, or promise that an issue will be addressed.

## Bug reports

Open an issue only when the problem is reproducible. Include the VoiceFlow version, Windows version, model backend, relevant settings, exact steps, expected result, observed result, and a short sanitized log excerpt. Never attach API keys, access tokens, personal recordings, private dictionaries, or unredacted configuration files.

Reports without reproduction steps or enough environment details may be closed without investigation. Compatibility reports involving games or anti-cheat software must name the specific game and input field.

## Feature proposals

Explain the concrete user problem, steps that trigger it, and the outcome you expect. Broad wish lists, personal customization requests, and proposals that cannot be tied to a concrete use case may be closed.

## Pull requests

Small, focused fixes are easiest to review. Keep model weights, recordings, personal settings, build output, and runtime binaries out of commits. For behavior changes, add or update tests and keep `specs/voiceflow/` in sync. Do not submit dependency updates without a clear compatibility reason.
