---
owns: "Approved rendering of agentkit terms in Korean and Japanese, terms kept as-is, and style choices for the localized READMEs"
volatility: evolving
reviewed: 2026-10-09
---

# Glossary

The single owner of how agentkit terms are written in each README language. Source language: English (`docs.source_locale`). Rules: [translation.md](../core/wiki/workflows/translation.md) «Terminology».

## Terms

`=` means "keep exactly as written in the source".

| Source term (en) | Meaning and context | ko | ja | Notes |
|---|---|---|---|---|
| agentkit | Product name of this kit | = | = | Never translated |
| AI coding agent | The kit's primary reader | AI 코딩 에이전트 | AI コーディングエージェント | |
| kit | This documentation kit | 키트 | キット | |
| single source of truth (SSOT) | One fact, one owning file | 단일 원천(SSOT) | 単一の情報源(SSOT) | Keep the `SSOT` abbreviation after the first use |
| wiki | The rule pages under `core/wiki/` | = | = | |
| role (agent) | An owner defined by an agent card | 역할(agent) | 役割(agent) | |
| role card | The file defining a role | 역할 카드 | 役割カード | |
| skill | An executable procedure | 스킬 | スキル | |
| stack pack | Language, framework, or infra knowledge file | = | = | Kept in English as a kit term |
| surface | The part of a system a role changes | 표면(surface) | 担当領域(surface) | Keep `surface` in parentheses |
| project binding | Paths and stack packs assigned to a role in the profile | 프로젝트 바인딩 | プロジェクトのバインディング | |
| profile | `.ai/project/profile.toml` | 프로필 | プロフィール | |
| overlay | The project-owned `.ai/project/` layer | 오버레이 | オーバーレイ | |
| plane | Governance, execution, quality, evolution | 평면 | プレーン | |
| department | A group of roles | 부서 | 部署 | |
| worktree | A Git worktree for one work unit | 워크트리 | ワークツリー | |
| issue | A hosting-platform issue | 이슈 | Issue | |
| pull request | A hosting-platform pull request | PR | プルリクエスト | |
| integration branch | The branch units start from and merge into (`policy.integration_branch`) | 통합 브랜치 | 統合ブランチ | |
| release branch | The branch releases come from (`policy.release_branch`) | 릴리스 브랜치 | リリースブランチ | |
| promotion | Pull request from the integration branch into a separate release branch at release | 승격(promotion) | 昇格(promotion) | |
| urgent fix | A fix a released version needs before the next promotion, merged straight into the release branch | 긴급 수정 | 緊急修正 | |
| translation | Producing text in another language | 번역 | 翻訳 | |
| work unit | One bounded piece of work with one owner, and its own issue and worktree when the profile uses them | 작업 단위 | 作業単位 | |
| capacity | CPU and memory available for running units at the same time | 가용 자원 | 利用可能なリソース | |
| install / update | The `install` and `update` commands and what they do | 설치 / 업데이트 | インストール / 更新 | Command names stay in code format |
| instruction file | A file a tool reads as standing instructions (`AGENTS.md`, `CLAUDE.md`) | 지침 파일 | 指示ファイル | |
| entry file | A generated file a tool reads at session start | 진입 파일 | エントリファイル | |
| generated file | A file `sync` renders; never edited by hand | 생성 파일 | 生成ファイル | |
| default branch | The hosting platform's default branch | 기본 브랜치 | デフォルトブランチ | |
| release / release tag | A published version and its `v<version>` tag | 릴리스 / 릴리스 태그 | リリース / リリースタグ | |
| tech radar | The watchlist page | = | = | |
| change intake | The kit's change-entry flow | = | = | |

## Style Notes

| Text type | Locale | Register and tone |
|---|---|---|
| README | ko | 합니다체; neutral, concise technical prose |
| README | ja | です・ます体; neutral, concise technical prose |
