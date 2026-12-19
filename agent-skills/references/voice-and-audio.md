# Voice and Audio Projects

The two repositories in this category are software projects, not general
agent skills. Consult them when a task involves speech capture, transcription,
voice synthesis, or adapting audio software.

## OmniVoice

Source: <https://github.com/k2-fsa/OmniVoice>

OmniVoice is a multilingual text-to-speech and voice-cloning project with
Python APIs and command-line tools for interactive demos, single inference,
and batch inference. Use it as an implementation reference or model/tool when
the requirement is speech generation. Read its current README and docs for
installation, supported languages, model use, hardware requirements, and input
audio requirements before attempting to run it.

Voice cloning can involve personal or biometric data. Only use reference audio
with appropriate permission, and do not imply that a generated voice is the
person's authentic recording.

## Handy

Source: <https://github.com/cjpais/Handy>

Handy is a cross-platform desktop speech-to-text application built with Tauri,
Rust, and a web frontend. Use it as a reference for desktop transcription,
model integration, microphone workflows, or local speech-to-text UX. It is not
a skill pack to install into an agent. Review its current development setup and
platform-specific prerequisites before building or running it.

## Choosing between them

- Convert text to generated speech or explore voice cloning: start with
  OmniVoice.
- Capture speech and produce text in a desktop application: start with Handy.
- Build speech features into CarrierCompass: inspect both as references, then
  choose libraries and models compatible with the existing product, hardware,
  privacy expectations, and deployment target. Do not transplant a whole
  application into this repository without an explicit requirement.

## Acquisition and safety

Read the current license and installation docs before downloading model weights,
audio assets, or dependencies. Review storage, network, microphone, and model
download behavior. Do not upload user audio to a service unless the user
requested or authorized that data flow.
