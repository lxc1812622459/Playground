# Bio-Pathway Studio (`challenge-83d4f050`)

SBGN-aligned Agent Skill for **生物机制图与通路图** (ZZU Playground Station · Period 2).

## Highlights
- **SBGN Biological Entities & Nomenclature (`pathway_builder.py`)**: 9 semantic entity types (upright protein capsules, italic DNA genes with bent promoter arrows, transmembrane receptors, multi-subunit complexes, ligands/metabolites, hexagonal drug inhibitors, biological process banners) + PTM badges (`P`, `Ub`, `Ac`, `Me`, `GTP`).
- **Subcellular Compartments & Phospholipid Bilayers**: Top-to-bottom spatial hierarchy (`Extracellular → Plasma Membrane → Cytoplasm → Nuclear Envelope with pores → Nucleus`) with automated receptor/compartment placement validation.
- **10 Dual-Encoded SBGN Interactions**: Activation, T-bar inhibition, phosphorylation (`+P`), ubiquitination (`+Ub`), binding, translocation, transcription, catalysis, indirect/putative (`?`), and undirected associations, plus synchronized `log2FC` diverging colorbar & legend.
- **Source-Preserving SVG Editing & 12-Gate Bio QA (`svg_editor.py`, `render_export.py`, `bio_qa.py`, `provenance_audit.py`)**: Full `<tspan>`/CSS surgical editing with `Before | After | Diff` strips, multi-backend PDF/PNG export, and `output_contract` auditing.

## Quick Verification
```bash
python3 self_test.py ./selftest_bio
```

See [SKILL.md](SKILL.md) and [SUBMISSION.md](SUBMISSION.md) for full details.
