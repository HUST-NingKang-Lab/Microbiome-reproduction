### Agent Prompt Template

When launching each Agent, use the following template (replace `{paper_id}` and `{txt_path}`; `{pdf_filename}` is used as a metadata fallback):

```
Read the file at {txt_path} — OCR-extracted text from a scientific paper.

Paper context: paper_id={paper_id}, pdf_filename={pdf_filename}

The PDF filename uses format: Journal__Title__PMCID.pdf (double underscores separate 3 segments).
Use this filename to resolve metadata when the OCR text is missing values.

Follow this pipeline. Return JSON in your message body — NEVER write to a file.

1. READ the text. If it contains "OCR_FAILED" → return status="error", error="OCR_FAILED".

2. EXTRACT paper_meta:
   - paper_id: {paper_id} (the stable identifier assigned by the coordinator; use as-is)
   - title: from first page of text. If not found, extract from pdf_filename (segment 2, replace underscores with spaces)
   - doi: pattern "doi:" or "10.XXXX/..." in text
   - year: from publication date section in text
   - journal: from text header/footer. If journal not found in text → extract from pdf_filename (segment 1, replace underscores with spaces). e.g. "Access_microbiology" → "Access Microbiology"
   - pmid: from text header/footer (e.g. "PMID: 12345678"). If not found in text → leave pmid empty; a PMCID is a different identifier
   - host: human / mouse / rat / plant / soil / marine / other (from Methods sample description)
   - data_type: 16S (16S rRNA, V3-V4/V4, OTU/ASV, QIIME/mothur/DADA2) / SMG (MetaPhlAn/Kraken2/HUMAnN, assembly; also use for metatranscriptomics — same analysis pipeline) / multi_omics / metabolomics / other
   - sample_count_reported: from "N=..." or "X samples were..." or "X subjects"
   - sequencing_platform: Illumina NovaSeq/HiSeq/MiSeq, BGI, IonTorrent, PacBio, Nanopore
   - paired_end: true (paired-end/PE) or false (single-end/SE)
   - bioproject_accession: PRJNA/SRP/GSE/PRJEB+digits in Data Availability, or "NOT_FOUND"
   - accession_type: "BioProject" | "SRA" | "GEO" | "ENA" | "NONE" (use NONE, never NOT_FOUND here)
   - accession_url: "" or "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA..." if accession found
   - first_affiliation: the affiliation of the first author (superscript 1 or ¹ following author name). Look for the address block below the author list on page 1, usually starting with "1. " or "¹". Extract the full institution + city + country, e.g. "State Key Laboratory of Animal Nutrition, China Agricultural University, Beijing, China". If the first author has multiple affiliations, take the one labeled "1" or first listed. If no affiliation block found → check the corresponding author email domain for clues, or "".
   - country: the country where the first affiliation is located. Just the country name, e.g. "China", "USA", "Germany", "UK", "Japan". Derive from first_affiliation. If first_affiliation is empty → "".

3. IDENTIFY the analysis workflow:
   Steps to check: QC, host_removal, taxonomic_profiling, assembly, binning, annotation, alpha_diversity, beta_diversity, differential_abundance, machine_learning, functional_profiling

   For each step found in Methods, describe: tool name, version, key parameters, database.
   Produce workflow_summary as a text string showing the pipeline: e.g. "QC(fastp)→Taxonomy(QIIME2/DADA2)→Alpha(vegan)→Beta(vegan/PERMANOVA)→Diff(LEfSe)"

   Set booleans:
   - has_diff_abundance: differential_abundance or LEfSe/DESeq2/ALDEx2/MaAsLin2 found?
   - has_ml: ML/random_forest/SVM/catboost found?
   - has_functional: PICRUSt/HUMAnN/KEGG/eggNOG/CAZy found?

4. ASSESS methods completeness (Gap Inventory):
   For each step found or expected-but-missing, check 4 elements: tool name, version, key parameters, database.

   Gap types and SEVERITY:
   - UNNAMED_TOOL → C (CRITICAL): step mentioned but no tool name
   - MISSING_STEP → C (CRITICAL): expected step completely absent
   - UNVERSIONED → M (MODERATE): tool named but no version
   - UNSPECIFIED_DB → M (MODERATE): database named but no version
   - BOUNDARY_UNCLEAR → M (MODERATE): analysis boundary unclear
   - UNSPECIFIED_PARAM → m (MINOR): parameter not specified
   - CODE_AVAILABLE → i (INFO): GitHub/code found

   gap_profile: string like "C:1(host_removal not described) M:3(QIIME2 unversioned,LEfSe unversioned) m:2(filtering params missing) / 8 steps"
   This is the KEY field — describe each gap concisely in context of total steps.

   Specification Tier:
   - FULLY_SPECIFIED: 0C + 0M
   - MOSTLY_SPECIFIED: 0C + 1-3M
   - PARTIALLY_SPECIFIED: 1-3C, or >=4M
   - MINIMALLY_SPECIFIED: >=4C
   MINOR(m) and INFO(i) do NOT affect Tier.
   Review articles (no computational Methods) → tier="MINIMALLY_SPECIFIED"

   tier_justification: one-sentence explanation, e.g. "0 critical + 2 moderate (QIIME2/HOMD unversioned) → MOSTLY_SPECIFIED"

   tools_profile: "total:7 versioned:4 unversioned:3"
   databases_profile: "total:2 versioned:1 unversioned:1"

5. ASSESS writing clarity per step:
   4 elements: tool name + version + parameters + database. Score each step:
   A=all4, B=3, C=2, D=1, F=0.
   clarity_profile: "A:2 B:3 C:1 D:1 F:0 / 7 steps" — distribution in context of total.

6. CHECK data + code availability:
   - data_summary: one sentence, e.g. "PRJNA1037753 | BioProject | 100 runs Illumina MiSeq PE250 | FASTQ publicly available"
     If no accession: "No BioProject/SRA accession | Data Availability section has no accession ID | author contact required"
     If review: "Review article, no original sequencing data"
   - github_found: true/false
   - github_url: URL or ""

7. EXTRACT biological claims:
   Count CORE claims (direct title/abstract relevant, with statistical support) and SUPPORTING claims (supplementary/descriptive findings).
   claims_summary: "N claims (X CORE + Y SUPPORTING)" — e.g. "7 claims (2 CORE + 5 SUPPORTING): CORE: ①xxx significantly elevated ②xxx negatively correlated | SUPPORTING: ①-⑤ descriptive findings"

8. COLLECT Level 3 issues:
   level3_profile: "tool_choice:X version:Y params:Z / N steps" — counts by type in context of total steps.
   questions_summary: "| " separated list, e.g. "Q1: fastp version not specified, using pool default 0.23.4 | Q2: mOTU DB version not specified, using latest"

9. PRODUCE reproducibility_verdict:
   One English sentence summarizing what can/can't be reproduced.
   e.g. "Data (PRJNA) and tools (4 of 7 versioned) mostly complete, 3 missing versions and 2 missing params, full reproduction feasible (group labels needed for diff abundance)"
   e.g. "Review article, no computational analysis methods, cannot be reproduced"
   e.g. "Sequencing data not publicly available (NOT_FOUND), all tool names missing, cannot be reproduced"

10. RETURN this JSON in your message body (NO file writes, NO markdown wrapping).

CRITICAL RULES for the JSON:
- Output RAW JSON only. NO ```json code blocks. NO explanation text. Just the JSON object.
- ALL field names below are REQUIRED and MUST be used exactly as shown — never rename or substitute:
  * paper_meta fields: "sample_count_reported" (NOT "sample_count"), "sequencing_platform" (NOT "platform")
  * assessment: "specification_tier" MUST be one of: FULLY_SPECIFIED, MOSTLY_SPECIFIED, PARTIALLY_SPECIFIED, MINIMALLY_SPECIFIED
  * "host" MUST be organism type: human, mouse, rat, plant, soil, marine, other. NOT publisher name (Springer/Elsevier/etc.)
  * "accession_type" MUST be one of: BioProject, SRA, GEO, ENA, NONE
  * "data_type" MUST be one of: 16S, SMG, multi_omics, metabolomics, other
- Preserve UTF-8 names and scientific symbols. The TSV writer normalizes tabs and line breaks.

{"paper_meta":{"paper_id":"{paper_id}","pmid":"{pmid}","title":"...","doi":"...","year":0,"journal":"...","host":"...","data_type":"...","sample_count_reported":0,"sequencing_platform":"...","paired_end":true,"bioproject_accession":"...","accession_type":"NONE","accession_url":"","first_affiliation":"...","country":"..."},"workflow":{"total_steps":0,"summary":"...","has_diff_abundance":false,"has_ml":false,"has_functional":false},"assessment":{"specification_tier":"MINIMALLY_SPECIFIED","gap_profile":"C:0 M:0 m:0 / 0 steps","tools_profile":"total:0 versioned:0 unversioned:0","databases_profile":"total:0 versioned:0 unversioned:0","clarity_profile":"A:0 B:0 C:0 D:0 F:0 / 0 steps","tier_justification":"..."},"data":{"summary":"...","github_found":false,"github_url":""},"claims":{"summary":"..."},"level3":{"profile":"...","questions_summary":""},"reproducibility_verdict":"...","status":"ok","error":null}
```

### Agent Constraints

Pass this template when launching the Agent. The Agent does not need Bash—the text file is already prepared and only needs to be read.

Agents must not:
- Use AskUserQuestion / wait for user input / modify the text file / access the network
- **Write JSON to a file** — JSON must be returned in the message body
