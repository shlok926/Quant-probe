# Quantum Flow Technologies — Enterprise Reporting & Container Cryptographic Discovery Blueprint

## Document Governance & Metadata
- **Document Title:** Enterprise Reporting Upgrade, Docker Image Scanning & Next-Gen Innovation Roadmap
- **Document ID:** QFT-DOC-2026-REPORT-DOCKER-BLUEPRINT-V1
- **Status:** APPROVED FOR FUTURE IMPLEMENTATION
- **Classification:** Internal Strategic Architecture & Capstone Blueprint
- **Created Date:** 2026-11-12
- **Author:** Quantum Flow Technologies Architecture Working Group

---

## 1. Executive Summary & Strategic Objectives

This document establishes the comprehensive technical specification and architectural blueprint for the next major evolution of the Quantum Flow PQC Platform. It consolidates two critical enterprise capabilities:

1. **Enterprise-Grade Executive & Compliance Reporting Engine:** Transforming raw scan telemetry into board-level, audit-ready visual reports featuring quantitative cryptographic risk scores, Mosca's theorem timelines, pure vector SVG visualizations, standalone printable HTML/PDF generation, and enriched CycloneDX 1.6 Cryptographic Bill of Materials (CBOM).
2. **Container & Docker Image Cryptographic Discovery:** Expanding discovery boundaries beyond network TLS and source archives to direct Docker/OCI container image inspection, auditing OS cryptographic shared libraries (`openssl`, `libssl`, `gnutls`), bundled X.509 digital certificates, and containerized application runtimes.
3. **Academic Capstone & Industry Sponsorship Positioning:** Structuring this platform to serve as a flagship final-year engineering capstone project with immense industry sponsorship potential from organizations transitioning to NIST Post-Quantum Cryptography standards (FIPS 203, FIPS 204, FIPS 205).

---

## 2. Enterprise Reporting Upgrade Specification

### 2.1 Core Mathematical & Risk Metrics

Enterprise security officers (CISOs), auditors, and board members require defensible, quantitative metrics rather than vague qualitative assessments. The upgraded reporting engine incorporates:

| Metric Name | Mathematical Definition / Calculation | Enterprise Context |
|---|---|---|
| **Maximum Asset QVI** | $\max_{i \in \text{Assets}} (\text{QVI}_i)$ on 0–1000 scale | Primary risk indicator defining the critical perimeter threat tier. |
| **Mean Cryptographic Exposure** | $\frac{1}{N} \sum_{i=1}^N \text{QVI}_i$ across all inventoried primitives | Quantifies organization-wide baseline vulnerability density. |
| **Shor Threat Exposure Ratio** | $\frac{\text{Count}(\text{Asymmetric Assets})}{\text{Total Assets}} \times 100\%$ | Proportion of primitives subject to polynomial-time Shor collapse (RSA, ECC, DH). |
| **Grover Margin Deficit Ratio** | $\frac{\text{Count}(\text{Symmetric Assets with Key } < 256\text{-bit})}{\text{Total Symmetric Assets}} \times 100\%$ | Identifies symmetric keys reduced to $< 128$-bit quantum security margin. |
| **Cryptographic Agility Index** | $\frac{\text{Configurable/Swappable Primitives}}{\text{Total Primitives}} \times 100\%$ | Measures ease of algorithm substitution without source code refactoring. |
| **Mosca's Theorem Risk Assessment** | Evaluation of inequality: $Z \le X + Y$ | Correlates shelf-life ($X$) and migration duration ($Y$) against CRQC arrival ($Z$). |

### 2.2 Standalone Enterprise HTML / Printable PDF Report

Currently, the platform exports raw Markdown, RFC 4180 CSV, and CycloneDX 1.6 JSON. The enterprise upgrade introduces a standalone, zero-dependency HTML executive report:

#### Architecture & Delivery:
- **Endpoint:** `GET /api/v1/assessments/{assessment_id}/reports/html`
- **Zero External CDN Dependencies:** All CSS, web fonts, and vector graphics are embedded directly as data URIs and inline SVG. The report opens and renders completely in isolated, air-gapped, and offline high-security environments.
- **Embedded Vector SVG Visualizations:**
  1. **Quantum Vulnerability Gauge:** Visual dial meter illustrating the exact QVI score, threat threshold, and risk tier (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `NEGLIGIBLE`).
  2. **Algorithm Family Donut Chart:** Proportional visualization of algorithm families (RSA, ECDSA, ECDH, AES, SHA, Post-Quantum).
  3. **Cryptographic Purpose Distribution:** Bar chart segregating assets into Digital Signatures, Key Exchange, Data Encryption, and Integrity Verification.
  4. **Key Size Histogram:** Distribution of key bit-lengths across asymmetric (1024, 2048, 3072, 4096, 256, 384) and symmetric primitives (128, 192, 256).
  5. **Mosca's Theorem Timeline Projection:** Interactive horizontal timeline plotting migration time against quantum adversary timelines.
- **Corporate Executive Layout & Header:**
  - Corporate logo, report title, target hostname, environment, criticality.
  - RFC 8785 Canonical JSON SHA-256 evidence integrity seal.
  - Non-technical Executive Summary briefing for non-cryptographer executive leadership.
- **Print-to-PDF Engine:** Native CSS `@media print` rules:
  - Strict `@page { size: A4; margin: 15mm; }` pagination.
  - Page-break controls (`break-inside: avoid;`) preventing orphaned table rows or split charts.
  - One-click print trigger button rendering a publication-grade PDF via the browser print dialog.

### 2.3 Enriched CycloneDX 1.6 CBOM & RFC 4180 CSV

- **CycloneDX 1.6 Enhancements:**
  - Include `cryptoProperties.quantumSecurityLevel` (NIST Levels 1, 2, 3, 5).
  - Explicit `cryptoProperties.nistStandard` tracking (`FIPS 203`, `FIPS 204`, `FIPS 205`).
  - Add execution provenance and canonical snapshot digests in the `metadata` envelope.
- **RFC 4180 CSV Enhancements:**
  - Preserve spreadsheet formula-injection neutralization (CWE-1236).
  - Append quantitative columns: `shor_vulnerable_flag`, `grover_effective_security_bits`, `nist_replacement_recommendation`, `migration_priority_phase`.

---

## 3. Docker & Container Image Cryptographic Discovery Specification

### 3.1 Motivation & Threat Modeling

Modern microservice ecosystems encapsulate applications inside Docker/OCI container images. In many enterprise incidents, the application source code may be clean, but the underlying container runtime is fundamentally compromised due to:
1. **Outdated OS Cryptographic Libraries:** Container base images bundling legacy OpenSSL 1.0/1.1 or vulnerable GnuTLS builds.
2. **Hardcoded Bundled Certificates:** Unmonitored private certificate authorities, self-signed test certificates, or weak RSA-1024/2048 root certificates bundled in `/etc/ssl/certs/`.
3. **Pre-compiled Binary Binaries:** Go or Rust static executables embedding uninventoried cryptographic libraries without manifest files.

### 3.2 Docker Image Scanner Architecture

The container scanner module is structured within `packages/scanner/docker/`:

```
packages/scanner/docker/
├── __init__.py
├── models.py          # Container metadata, image layers, package descriptors
├── extractor.py       # OCI / Docker tarball layer unpacker with sandbox boundaries
├── os_packages.py     # dpkg, apk, rpm cryptographic library auditor
├── cert_scanner.py    # In-image X.509 certificate and keystore discoverer
└── collector.py       # Orchestrator integrating container telemetry into canonical CBOM
```

#### Step 1: Safe OCI/Docker Layer Decompression (`extractor.py`)
- Accepts exported image archives (`docker save <image> -o image.tar` or registry tarballs).
- Validates `manifest.json` and parses image configuration layers.
- Enforces strict security sandbox invariants from [archive.py](file:///d:/Desktop/quantum-flow-pqc-platform/packages/scanner/source/archive.py):
  - Ceiling on uncompressed volume (max 250 MB).
  - Maximum layer file count bounds (max 50,000 files).
  - Strict path-traversal / Zip-Slip neutralization (resolving symlinks and checking `base_dir` containment).

#### Step 2: Operating System Package Auditing (`os_packages.py`)
The extractor parses native package manager databases within container filesystem layers:
- **Debian / Ubuntu:** `/var/lib/dpkg/status`
- **Alpine Linux:** `/lib/apk/db/installed`
- **Red Hat / Fedora / CentOS:** `/var/lib/rpm` or `/usr/share/rpm`

It targets core cryptographic packages:
- `openssl`, `libssl1.1`, `libssl3`
- `gnutls`, `libgnutls30`
- `libgcrypt20`, `nss`
- `crypto-policies` (verifying FIPS mode compliance)

#### Step 3: Container Certificate Discovery (`cert_scanner.py`)
- Traverses standard container certificate storage locations:
  - `/etc/ssl/certs/`
  - `/etc/pki/ca-trust/`
  - `/usr/local/share/ca-certificates/`
- Extracts `.crt`, `.pem`, `.der`, and `.cer` files.
- Feeds certificates directly into [collector.py](file:///d:/Desktop/quantum-flow-pqc-platform/packages/scanner/tls/collector.py) `X509CertificateParser` to evaluate:
  - Subject Public Key Info (SPKI) algorithm and bit length.
  - Signature algorithm quantum vulnerability.
  - Validity expiration date vs. quantum vulnerability horizon.

#### Step 4: Application Source & Manifest Discovery
- Automatically detects application directories (`/app`, `/workspace`, `/src`, `/var/www`).
- Dispatches existing `DependencyScanner` on `package.json`, `requirements.txt`, `pom.xml`, and `poetry.lock`.
- Dispatches existing `SourceScanner` for Python AST and JavaScript/TypeScript regex discovery.

---

## 4. DevSecOps & CI/CD Pipeline Hardening

To ensure our own deployment artifacts satisfy enterprise security audits, the CI/CD pipeline in [.github/workflows/ci.yml](file:///d:/Desktop/quantum-flow-pqc-platform/.github/workflows/ci.yml) will incorporate automated container scanning:

### 4.1 Automated Trivy Container Image Scan
Add the following job to GitHub Actions to scan our `services/api` and `apps/web` Dockerfiles:

```yaml
  container-security:
    name: Container Security & Vulnerability Scan (Trivy)
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Build API Docker Image
        run: docker build -t quantumflow-api:test -f services/api/Dockerfile .

      - name: Run Trivy Vulnerability Scanner
        uses: aquasecurity/trivy-action@master
        with:
          image-ref: 'quantumflow-api:test'
          format: 'table'
          exit-code: '0'
          ignore-unfixed: true
          vuln-type: 'os,library'
          severity: 'CRITICAL,HIGH'
```

---

## 5. Next-Generation Industry Innovations (Future Horizon)

Beyond static Docker tarball scanning, the platform can be scaled with advanced enterprise capabilities:

```mermaid
flowchart LR
    subgraph Phase1["Phase 1: Foundational"]
        R1["Enterprise HTML/PDF Reports"]
        D1["Docker Archive (.tar) Layer Scanner"]
        C1["CI/CD Trivy Pipeline Scan"]
    end

    subgraph Phase2["Phase 2: Cloud Native"]
        R2["Registry Webhooks (ECR/GCR/DockerHub)"]
        D2["Binary ELF Symbol Crypto Inspection"]
        A2["Automated Dockerfile PQC Remediator"]
    end

    subgraph Phase3["Phase 3: Cutting-Edge"]
        E3["eBPF Runtime Crypto Observability"]
        K3["Kubernetes Admission Controller (OPA/Kyverno)"]
    end

    Phase1 --> Phase2
    Phase2 --> Phase3
```

1. **Direct Container Registry Webhooks:** Connects to AWS ECR, Azure ACR, and Google Artifact Registry. Pushing an image automatically triggers a background CBOM extraction.
2. **Dynamic ELF Binary Inspection:** Inspects compiled binaries (Go, Rust, C++) for cryptographic function symbols (`RSA_public_encrypt`, `EVP_PKEY_new`) without requiring source code.
3. **Automated Dockerfile PQC Remediator:** Suggests exact Dockerfile patches (e.g. migrating `python:3.9-slim` to `python:3.12-bookworm` with OQS provider support).
4. **eBPF-Based Runtime Cryptographic Observability:** Attaches non-intrusive eBPF tracepoints to kernel socket handshakes and OpenSSL `SSL_read`/`SSL_write` hooks to observe live cryptographic communication across containers.

---

## 6. Academic Capstone & Industry Sponsorship Potential

### 6.1 Capstone Evaluation & Project Standing
This project operates at the intersection of **Applied Cryptography**, **Quantum Information Science**, **Software Supply Chain Security**, and **Enterprise Distributed Systems**. 

Key points that make it a top-tier final-year capstone:
- **Global Industry Relevance:** The US Government (NIST, NSA, CISA) has mandated that federal systems begin PQC migration immediately, with classical public-key cryptography completely phased out by 2030–2035.
- **Formal Standards Compliance:** Implements official NIST Post-Quantum Standards:
  - **FIPS 203:** Module-Lattice-Based Key-Encapsulation Mechanism (ML-KEM).
  - **FIPS 204:** Module-Lattice-Based Digital Signature Algorithm (ML-DSA).
  - **FIPS 205:** Stateless Hash-Based Digital Signature Algorithm (SLH-DSA).
- **Mathematical Rigor:** Applies Mosca's Theorem ($Z \le X + Y$) and deterministic quantum vulnerability indexing rather than superficial heuristics.

### 6.2 Industry Grants & Sponsorship Pathways
Due to the global urgency of quantum migration, this platform is well-positioned for:
1. **Linux Foundation Post-Quantum Cryptography Alliance (PQCA):** Opportunities for academic project grants and open-source foundation backing.
2. **Open Source Security Foundation (OpenSSF):** Grants for supply-chain cryptographic inventory (CBOM tooling).
3. **Cloud & Security Vendor Incubators:** Programs from AWS, Google Cloud for Startups, IBM Quantum, and Microsoft for Startups.
4. **Research Publication Avenues:** The architecture and empirical discovery methodology can be authored as an academic research paper for submission to IEEE Access, ACM CCS Workshops, or Springer Lecture Notes in Computer Science (LNCS).

