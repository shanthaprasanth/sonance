# Security Policy

## Supported versions

Security fixes are provided for the latest released version of Sonance only.
Older releases are not patched.

## Reporting a vulnerability

**Do not open a public GitHub issue for security concerns.**

Email the maintainer instead. Include:

- A description of the issue and its impact
- Steps to reproduce
- The Sonance version and Linux distribution involved
- Whether EasyEffects, PipeWire and WirePlumber are installed

## Scope

Sonance is a local desktop application. It does not:

- Make network requests
- Handle credentials or secrets
- Run with elevated privileges
- Modify system files outside `$XDG_CONFIG_HOME/aegis-audio/` and
  EasyEffects' own configuration directory

In-scope issues are local audio-processing or settings bugs that could affect
other users' sessions. Out of scope: issues requiring physical access, issues
in third-party components (EasyEffects, PipeWire, WirePlumber, Qt, Python),
and issues in unsupported distributions.

## Response

Every report receives an acknowledgement within 7 days. Fixes are released as
a new version and described in CHANGELOG.md without crediting the reporter
unless they ask to be credited.
