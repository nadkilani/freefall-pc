# Choosing a Windows voice and screen assistant

**December 17, 2026** · [Jump Master](../README.md) · [Search method](#search-method)

If you want a pointer to a named button without a cloud account, try Jump Master’s **Local commands** in **Guide**. If you need an ARM64 package, see elreco’s OpenDive. If a signed installer is essential, check Opensky’s current Windows publisher details. For an offline exercise without desktop permissions, Valen’s Open Skydive has a practice canvas.

This is a reading guide to 20 other projects. The first link in each row points to project documentation and the second to a release. Features are project claims and can vary by platform. Release files were checked by name. We did not run or audit third-party binaries. There is no overall score because the projects solve different problems.

## Getting started

| Project | Release or setup | Standout choice | Lesson for Jump Master |
|---|---|---|---|
| [saadkamal/opensky](https://github.com/saadkamal/opensky/blob/57b982d982fbd126dead40c06f2dbcadb8a16576/README.md) | [v0.9.0](https://github.com/saadkamal/opensky/releases/tag/v0.9.0) · EXE + ZIP | The project reports signed Windows downloads and a microphone test during setup. | Show the publisher and let users check speech before they need it. |
| [Valen-Team/open-skydive](https://github.com/Valen-Team/open-skydive/blob/08a2cd6163390f510f7b582719308aa66532abb5/README.md) | [v0.6.0](https://github.com/Valen-Team/open-skydive/releases/tag/v0.6.0) · EXE | An offline practice canvas works without a key or desktop permission. | Keep a simulated path, then offer a separate sample window for real controls. |
| [Anil-matcha/open-skydive](https://github.com/Anil-matcha/open-skydive/blob/2cf394e8f935f0ac3c2e3b9047c1d0f1460cc88b/README.md) | [v0.1.3](https://github.com/Anil-matcha/open-skydive/releases/tag/v0.1.3) · MSI | Documents a diagnostic command for permissions, keys and models. Its release includes an SBOM. | Identify missing prerequisites before a task and publish dependency inventories. |
| [EschatiaLabs/localdive](https://github.com/EschatiaLabs/localdive/blob/2b671e44d0fc857ce9d7d6db547f62b660780bf5/README.md) | [v0.2.1](https://github.com/EschatiaLabs/localdive/releases/tag/v0.2.1) · npm setup | Uses local models and ranks actions against accessibility labels and screenshots. | Separate exact-label commands from hardware-intensive local inference. |
| [pesach/Parachuting](https://github.com/pesach/Parachuting/blob/979f24f956bc1ff3a039a66e16fc63320fc5c341/README.md) | [v0.1.0-preview.12](https://github.com/pesach/Parachuting/releases/tag/v0.1.0-preview.12) · Preview EXE + ZIP | Starts with read-only questions and shows Windows background actions separately. | Teach pointing before asking users to authorize an action. |

## Control and interruptions

| Project | Release or setup | Standout choice | Lesson for Jump Master |
|---|---|---|---|
| [lymvista/DeskDive](https://github.com/lymvista/DeskDive/blob/fb6b50b8513f6c109d0523ce69429b7c7c8104f4/README.md) | [v0.3.0](https://github.com/lymvista/DeskDive/releases/tag/v0.3.0) · ZIP | Documents local Ollama and Whisper, physical takeover and confirmation controls. | Explain local speech and local screen processing separately. |
| [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall/blob/8fc22dd0255aebf05d1aa777dd2920ebdcdd472a/README.md) | [v0.3.0](https://github.com/walidboulanouar/freefall/releases/tag/v0.3.0) · MSI | Upstream ships a Windows preview and documents a first-run model-free dry run. | Explain the Windows edition’s differences and credit the shared engine. |
| [RandoTechNerd/FreeFall](https://github.com/RandoTechNerd/FreeFall/blob/5e9a38f77743edda6fc7c6762708dac53cc9eefc/README.md) | [v0.3.1](https://github.com/RandoTechNerd/FreeFall/releases/tag/v0.3.1) · EXE | Gives voice examples for arranging windows and documents mouse and voice interruption. | Make cancellation prominent and test it with keyboard focus elsewhere. |
| [Ray-zuo/DeepDive](https://github.com/Ray-zuo/DeepDive/blob/d93341895cf36167330de9540c430054c71b1bed/README.md) | [v0.2.0](https://github.com/Ray-zuo/DeepDive/releases/tag/v0.2.0) · EXE | Combines cached Windows accessibility data with a floating voice interface. | Measure response time and verify that stale controls cannot be pressed. |
| [Freefall-Windows/Freefall-Windows](https://github.com/Freefall-Windows/Freefall-Windows/blob/a58a42b2bfe5aaaca3c45aff38c56269e4bece70/README.md) | [v0.2.0](https://github.com/Freefall-Windows/Freefall-Windows/releases/tag/v0.2.0) · ZIP | Describes DXGI frame differences and a dry-run gate. | Measure idle frame traffic alongside latency on changing screens. |

## Privacy, packaging and proof

| Project | Release or setup | Standout choice | Lesson for Jump Master |
|---|---|---|---|
| [icodehq/icode-dive](https://github.com/icodehq/icode-dive/blob/6a2f5632c45bf0fc58f78e3cb7f2c440be3ac82d/README.md) | [v0.3.1](https://github.com/icodehq/icode-dive/releases/tag/v0.3.1) · EXE | Labels scripted demo footage and distinguishes offline checks from live protocol results. | Show failure counts and test conditions beside successful runs. |
| [BOT-HARI-01/opendive](https://github.com/BOT-HARI-01/opendive/blob/bfcff28a372b513e18272d22c9aef7701f2fdd55/README.md) | [v0.3.3](https://github.com/BOT-HARI-01/opendive/releases/tag/v0.3.3) · EXE | Ships checksums, Sigstore bundles and provenance files alongside binaries. | Publish verifiable build provenance as well as hashes. |
| [elreco/opendive](https://github.com/elreco/opendive/blob/2b062df208c70cd80608efecc17575a12037981a/README.md) | [v1.4.0](https://github.com/elreco/opendive/releases/tag/v1.4.0) · EXE + ZIP | Offers Windows x64 and ARM64 packages and explains its Store channel. | State the supported architecture beside each download. |
| [web-casa/divemakeup](https://github.com/web-casa/divemakeup/blob/5b21c46902f6724e8c5d898ebf4def8666fc7f18/README.md) | [v0.2.3](https://github.com/web-casa/divemakeup/releases/tag/v0.2.3) · MSIX + ZIP | Describes a read-only default and masking around sensitive windows. | Test with visible dummy secrets before promising pixel protection. |
| [ThinkFlowLab/openSkydive](https://github.com/ThinkFlowLab/openSkydive/blob/a4738ad1bc01ba22d5305ee55565b77ed58a9e69/README.md) | [v0.1.0](https://github.com/ThinkFlowLab/openSkydive/releases/tag/v0.1.0) · EXE | Explains three interaction modes and combines accessibility data with screenshots. | Describe each mode by what users will actually see change. |

## Other Windows approaches

| Project | Release or setup | Standout choice | Lesson for Jump Master |
|---|---|---|---|
| [colonelpanic8/freefall](https://github.com/colonelpanic8/freefall/blob/bb632c905b34e1a350e766caf0f8bc434ce902f5/README.md) | [v0.12.6](https://github.com/colonelpanic8/freefall/releases/tag/v0.12.6) · EXE + ZIP | Shows a compact overlay and discloses its Codex account and Skydive access requirements. | Put account requirements before the download. |
| [wuhene/freefall-windows](https://github.com/wuhene/freefall-windows/blob/a43194b5eaf116c5cff2f49af93f2d7764d1d64e/README.md) | [v0.3.3](https://github.com/wuhene/freefall-windows/releases/tag/v0.3.3) · ZIP | Offers bilingual setup material with a Windows interface preview. | Keep screenshots and setup language in sync with each release. |
| [spixyy7/freefall-windows](https://github.com/spixyy7/freefall-windows/blob/501f2e90af849ed108c40baca3e8a8ad7dccb785/README.md) | [v0.2.0-windows.5](https://github.com/spixyy7/freefall-windows/releases/tag/v0.2.0-windows.5) · EXE + ZIP | Documents a JSON-lines voice bridge and distinct sign-in or key options. | Give integrations an explicit permission model and examples. |
| [GPTmadeit/dyad-freefall](https://github.com/GPTmadeit/dyad-freefall/blob/107ae737be3a5675abb7162875d4320c92a5f090/README.md) | [v0.6.0](https://github.com/GPTmadeit/dyad-freefall/releases/tag/v0.6.0) · ZIP | Saved plans lead to approval, a Windows run and inspectable results. | Let users inspect the steps before repeating a task. |
| [munimtechnologies/munim-computer-use](https://github.com/munimtechnologies/munim-computer-use/blob/7dd14d243ec127bc721110d65bd72531323b1f2f/README.md) | [v0.19.0](https://github.com/munimtechnologies/munim-computer-use/releases/tag/v0.19.0) · ZIP | Provides an MCP backend with element-based actions and platform-specific performance notes. | Publish reproducible Windows measurements separately from model time. |

## What we would prioritize

| Priority | Deliverable | How to tell it works |
|---|---|---|
| 1 | [Interrupted-reply and approval fixes](https://github.com/nadkilani/jump-master/pull/58) | Malformed, blocked and incomplete test replies produce no unexpected presses. Valid instructions still work. |
| 2 | [Windows practice window](https://github.com/nadkilani/jump-master/pull/59) | A user can try Guide, add one star and decline Send without using a private document or API key. |
| 3 | [Signed releases](https://github.com/nadkilani/jump-master/issues/35) | Windows shows the expected verified publisher. A tampered or untrusted update is rejected. |
| 4 | [Setup diagnostics](https://github.com/nadkilani/jump-master/issues/26) | A user can distinguish a missing speech pack, an inaccessible app and an unavailable model before sending a screenshot. |
| 5 | [Screen privacy](https://github.com/nadkilani/jump-master/issues/17) | A fixture with visible dummy secrets proves what is removed from both pixels and accessible text. |

The first two proposals are separate from the public [0.4.0 preview](https://github.com/nadkilani/jump-master/releases/tag/v0.4.0). Use Dry run or Guide on that preview. The [0.4.2 Windows report](https://github.com/nadkilani/jump-master/blob/d770c316c5e0bbc89369df89fede119872f3a43d/pc/QA-0.4.2.md) covers local builds only.

## Search method

We searched public GitHub repositories by name, description, topic and README. The 16 queries below yielded 2,690 matches across 1,299 distinct repositories before the rename and Jump Master’s About update. The search included Skydive and SkyDrive variants, upstream forks, independent ports and related computer-use tools. Cloud storage, sports, games, link collections and unchanged forks account for some incidental matches.

GitHub returned a latest release for 284 repositories. In 128 cases at least one asset name looked like a Windows package. We checked up to 40 files per latest release for EXE, MSI, MSIX, AppX and Windows-labeled archives. This screen can miss preview-only releases, source installs, package managers and unusual filenames. A Windows filename alone does not establish that an app is relevant or usable.

The README screen covered 1,272 repositories, including all 128 package matches. Fourteen requests returned 404 and the API omitted the text of 13 oversized files. We counted mentions of topics such as local operation or approvals only to guide further reading. A mention can describe a limitation or a planned feature.

We chose examples with concrete documentation of onboarding, permission boundaries, local operation, installation or task control. The table includes preview and source-install examples when relevant. Search indexing, private repositories and changes during pagination limit coverage. A missing project or feature here does not mean it does not exist.

<details>
<summary>GitHub repository searches and result counts</summary>

Each query also used `is:public`. Results were fetched in pages of 100 and deduplicated by repository name with owner.

| Query | Matches |
|---|---:|
| `skydive windows in:name,description,topics` | 129 |
| `skydive pc in:name,description,topics` | 10 |
| `freefall windows in:name,description,topics fork:true` | 127 |
| `"freefall pc" in:name,description,readme fork:true` | 6 |
| `"skydive for windows" in:name,description,readme` | 20 |
| `"skydive for pc" in:name,description,readme` | 0 |
| `"skydrive" "openai" "desktop" in:name,description,readme` | 10 |
| `"skydive" "openai" "windows" in:name,description,readme` | 719 |
| `"freefall" "skydive" "windows" in:name,description,readme` | 300 |
| `"skydive" "voice" "windows" in:name,description,readme` | 727 |
| `"freefall" "walidboulanouar" "windows" in:readme` | 149 |
| `skydive openai in:name,description,topics` | 189 |
| `"skydrive" "voice" "computer use" in:readme` | 6 |
| `"desktop" "voice" "computer use" windows in:description stars:>10` | 1 |
| `freefall in:name fork:only pushed:>=2026-12-10 stars:>0` | 70 |
| `skydive in:name windows in:readme fork:only stars:>0` | 227 |

</details>
