# Foundation and product policy

[日本語](../../creative/foundation.md)

Status: proposed design, not implementation evidence. Reviewed 2026-12-31. This is a design summary; linked Japanese sections and Issues retain detailed acceptance criteria.
## #748 Independent distribution
Each application has standalone GUI and CLI, bundled versioned dependencies, clean-environment smoke tests, platform inventory, signing, SBOM and rollback. GPU and AI are optional where not needed.
## #778–780 Integration
Use versioned capability descriptors, typed invocation and result contracts, lazy adapters, structured errors, permissions and cancellation. Reuse canonical CLI-Anything contracts: JSON stdout, diagnostics stderr, noninteractive execution and explicit dry-run. MCP starts with stdio, restricted roots, read-only and nondestructive capabilities; external costs require approval.
## #787–789 Projects and boundaries
Readable UTF-8 manifests with stable IDs, schema versions, relative assets, unknown-field preservation, migration copies and atomic writes. Folder exchange first, optional ZIP with traversal protection. Integrated GUI starts without installed apps; individual GUI/CLI work independently. Discover optional external apps lazily through public contracts; no fixed paths or private imports.
## #794 Knowledge kits
Versioned software-specific SKILL.md, manifest, topics, sources, licenses and verified dates. Offline search, progressive reading, compatibility warnings and explicit execution approval.
## #815 Licensing
External integrations are not excluded by license category; respect terms, redistribution and combined-work obligations. Embedded code and required dependencies should permit commercial and noncommercial use, modification, redistribution and future proprietary licensing (MIT, Apache-2.0, BSD). Strong copyleft is normally excluded from embedding; exceptions require owner approval and legal review. Review LGPL/MPL individually. Track transitive dependencies, patents, notices, contributor rights, models, assets, codecs and fonts in inventories/SBOM. Existing grants remain valid; no current MIT change.
