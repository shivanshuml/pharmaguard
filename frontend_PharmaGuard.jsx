import { useState, useRef, useCallback } from "react";

// ── API Config ────────────────────────────────────────────────────────────────
// In production set VITE_API_BASE_URL env var; falls back to same-origin
const API_BASE = (typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL)
  ? import.meta.env.VITE_API_BASE_URL
  : "http://localhost:8000";

// Calls FastAPI backend — passes Gemini key so backend can also call Gemini
async function callAnalyzeAPI({ vcfFile, drugs, generateExplanation, apiKey }) {
  const form = new FormData();
  form.append("vcf_file", vcfFile);
  form.append("drugs", drugs.join(","));
  form.append("generate_explanation", String(generateExplanation));
  if (apiKey) form.append("api_key", apiKey);

  const res = await fetch(`${API_BASE}/api/v1/analyze`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `Server error ${res.status}`);
  }
  return res.json();    // { results: [...], total_drugs_analyzed, analysis_id }
}

// ── Fallback: pure client-side analysis (used when backend unreachable) ───────
const GENE_VARIANTS = {
  CYP2D6:  { rs3892097: { star: "*4", effect: "loss", name: "CYP2D6*4 (splicing defect)" }, rs35742686: { star: "*3", effect: "loss", name: "CYP2D6*3 (frameshift)" }, rs5030655: { star: "*6", effect: "loss", name: "CYP2D6*6 (deletion)" }, rs16947: { star: "*2", effect: "reduced", name: "CYP2D6*2 (R296C)" }, rs1135840: { star: "*10", effect: "reduced", name: "CYP2D6*10 (P34S)" } },
  CYP2C19: { rs4244285: { star: "*2", effect: "loss", name: "CYP2C19*2 (splice defect)" }, rs4986893: { star: "*3", effect: "loss", name: "CYP2C19*3 (premature stop)" }, rs12248560: { star: "*17", effect: "gain", name: "CYP2C19*17 (ultrarapid)" } },
  CYP2C9:  { rs1799853: { star: "*2", effect: "reduced", name: "CYP2C9*2 (R144C)" }, rs1057910: { star: "*3", effect: "loss", name: "CYP2C9*3 (I359L)" } },
  SLCO1B1: { rs4149056: { star: "*5", effect: "reduced", name: "SLCO1B1*5 (V174A)" } },
  TPMT:    { rs1800462: { star: "*2", effect: "loss", name: "TPMT*2 (A80P)" }, rs1142345: { star: "*3C", effect: "loss", name: "TPMT*3C (Y240C)" } },
  DPYD:    { rs3918290: { star: "*2A", effect: "loss", name: "DPYD*2A (IVS14+1G>A)" }, rs67376798: { star: "c.2846A>T", effect: "reduced", name: "DPYD c.2846A>T" } },
};
const DRUG_GENE_MAP = {
  CODEINE:      { gene: "CYP2D6",  phenotypeRisk: { PM: { label:"Toxic", severity:"critical", recommendation:"AVOID codeine. PM cannot convert codeine to morphine. Life-threatening risk. Use acetaminophen/NSAIDs." }, IM: { label:"Adjust Dosage", severity:"moderate", recommendation:"25–50% dose reduction. Monitor for analgesia failure. Non-opioid preferred." }, NM: { label:"Safe", severity:"none", recommendation:"Standard codeine dosing per label." }, RM: { label:"Adjust Dosage", severity:"moderate", recommendation:"Select alternative analgesic; codeine may be inadequate." }, URM: { label:"Toxic", severity:"critical", recommendation:"CONTRAINDICATED. Ultra-rapid morphine conversion causes fatal respiratory depression." } } },
  WARFARIN:     { gene: "CYP2C9",  phenotypeRisk: { PM: { label:"Adjust Dosage", severity:"high", recommendation:"Reduce dose 50–75%. Daily INR monitoring week 1. Use CPIC genotype-guided dosing algorithm." }, IM: { label:"Adjust Dosage", severity:"moderate", recommendation:"Reduce starting dose 25–50%. Weekly INR during initiation." }, NM: { label:"Safe", severity:"none", recommendation:"Standard warfarin dosing. INR monitoring per protocol." }, RM: { label:"Safe", severity:"low", recommendation:"Standard starting dose, monitor INR." }, URM: { label:"Safe", severity:"low", recommendation:"Standard dose; may need higher dose to maintain therapeutic INR." } } },
  CLOPIDOGREL:  { gene: "CYP2C19", phenotypeRisk: { PM: { label:"Ineffective", severity:"high", recommendation:"Clopidogrel ineffective. Switch to prasugrel or ticagrelor per CPIC Grade A." }, IM: { label:"Adjust Dosage", severity:"moderate", recommendation:"Reduced activation. Consider prasugrel/ticagrelor for ACS/PCI." }, NM: { label:"Safe", severity:"none", recommendation:"Standard clopidogrel 75 mg/day." }, RM: { label:"Safe", severity:"low", recommendation:"Standard dose; monitor for bleeding (enhanced inhibition)." }, URM: { label:"Adjust Dosage", severity:"moderate", recommendation:"Enhanced activation; monitor for bleeding events." } } },
  SIMVASTATIN:  { gene: "SLCO1B1", phenotypeRisk: { PM: { label:"Toxic", severity:"high", recommendation:"High myopathy/rhabdomyolysis risk. Use ≤20mg or switch to pravastatin/rosuvastatin." }, IM: { label:"Adjust Dosage", severity:"moderate", recommendation:"Limit to ≤40mg/day. Monitor CK and myalgia symptoms." }, NM: { label:"Safe", severity:"none", recommendation:"Standard simvastatin dosing per ACC/AHA." }, RM: { label:"Safe", severity:"none", recommendation:"Standard dosing." }, URM: { label:"Safe", severity:"none", recommendation:"Standard dosing." } } },
  AZATHIOPRINE: { gene: "TPMT",    phenotypeRisk: { PM: { label:"Toxic", severity:"critical", recommendation:"Life-threatening myelosuppression. Use 6–10% of dose if essential; consider alternative immunosuppressant." }, IM: { label:"Adjust Dosage", severity:"high", recommendation:"Reduce dose 30–70%. Weekly CBC for first month, then monthly." }, NM: { label:"Safe", severity:"none", recommendation:"Standard azathioprine dosing. Monthly CBC." }, RM: { label:"Safe", severity:"low", recommendation:"Standard dose; monitor for reduced efficacy." }, URM: { label:"Safe", severity:"low", recommendation:"Standard dose; may need higher for efficacy." } } },
  FLUOROURACIL: { gene: "DPYD",    phenotypeRisk: { PM: { label:"Toxic", severity:"critical", recommendation:"CONTRAINDICATED. Fatal toxicity (mucositis, neurotoxicity, myelosuppression). Use alternative chemotherapy." }, IM: { label:"Adjust Dosage", severity:"high", recommendation:"Reduce starting dose 25–50% per CPIC/ESMO. Enhanced toxicity surveillance." }, NM: { label:"Safe", severity:"none", recommendation:"Standard fluorouracil dosing per oncology protocol." }, RM: { label:"Safe", severity:"low", recommendation:"Standard dosing." }, URM: { label:"Safe", severity:"low", recommendation:"Standard dosing." } } },
};
const PHENOTYPE_LABELS = { PM:"Poor Metabolizer", IM:"Intermediate Metabolizer", NM:"Normal Metabolizer", RM:"Rapid Metabolizer", URM:"Ultrarapid Metabolizer", Unknown:"Unknown" };

function parseVCFClient(text) {
  const lines = text.split("\n"); let patientId = "PATIENT_001"; const variants = [];
  for (const line of lines) {
    if (line.startsWith("##SAMPLE")) { const m = line.match(/ID=([^,>]+)/); if (m) patientId = m[1]; continue; }
    if (line.startsWith("#")) { if (line.startsWith("#CHROM")) { const c = line.split("\t"); if (c.length > 9 && c[9].trim() && !["FORMAT","SAMPLE",""].includes(c[9].trim())) patientId = c[9].trim(); } continue; }
    const p = line.trim().split("\t"); if (p.length < 5) continue;
    const [chrom,pos,id,ref,alt,,, info] = p;
    const infoMap = {}; (info||"").split(";").forEach(t => { const [k,v]=t.split("="); if(k) infoMap[k]=v||true; });
    const rsid = id?.startsWith("rs") ? id : infoMap.RS ? `rs${infoMap.RS}` : null;
    variants.push({ chrom, pos, rsid, ref, alt, gene: infoMap.GENE||null, star: infoMap.STAR||null });
  }
  return { patientId, variants };
}
function inferPhenotypeClient(effects) {
  const lof=effects.filter(e=>e==="loss").length, red=effects.filter(e=>e==="reduced").length, gain=effects.filter(e=>e==="gain").length;
  if (!effects.length) return "NM"; if (gain>=1&&lof===0&&red===0) return "URM"; if (lof>=2) return "PM"; if (lof===1||(lof===0&&red>=2)) return "IM"; if (red===1) return "RM"; return "NM";
}
function analyzeClientSide(drugs, vcfText) {
  const parsed = parseVCFClient(vcfText);
  return drugs.map(drug => {
    const info = DRUG_GENE_MAP[drug]; if (!info) return null;
    const { gene, phenotypeRisk } = info; const kb = GENE_VARIANTS[gene]||{};
    const detected=[]; const effects=[]; const stars=[];
    for (const v of parsed.variants) {
      const kb_e = kb[v.rsid];
      if (kb_e) { detected.push({ rsid:v.rsid, gene, star_allele:kb_e.star, effect:kb_e.effect, name:kb_e.name, chromosome:v.chrom, position:v.pos, ref:v.ref, alt:v.alt }); effects.push(kb_e.effect); stars.push(kb_e.star); }
    }
    const phenotype = inferPhenotypeClient(effects);
    const dip = stars.length>=2 ? `${stars[0]}/${stars[1]}` : stars.length===1 ? `${stars[0]}/*1` : "*1/*1";
    const risk = phenotypeRisk[phenotype] || { label:"Unknown", severity:"none", recommendation:"Insufficient data." };
    const conf = detected.length>0 ? Math.min(0.80+detected.length*0.04,0.95) : 0.60;
    return { patient_id:parsed.patientId, drug, timestamp:new Date().toISOString(),
      risk_assessment:{ risk_label:risk.label, confidence_score:parseFloat(conf.toFixed(3)), severity:risk.severity },
      pharmacogenomic_profile:{ primary_gene:gene, diplotype:dip, phenotype, phenotype_label:PHENOTYPE_LABELS[phenotype]||"Unknown", detected_variants:detected },
      clinical_recommendation:{ action:risk.recommendation, cpic_guideline:`https://cpicpgx.org/guidelines/guideline-for-${drug.toLowerCase()}/`, monitoring_required:risk.severity!=="none" },
      llm_generated_explanation:null,
      quality_metrics:{ vcf_parsing_success:true, variants_detected:parsed.variants.length, gene_variants_matched:detected.length, analysis_version:"PharmaGuard-1.0-client" }
    };
  }).filter(Boolean);
}

// ── Styles ────────────────────────────────────────────────────────────────────
const RISK_STYLES = {
  Safe:           { bg:"#0d2b1a", border:"#00e676", text:"#00e676", badge:"#00c853" },
  "Adjust Dosage":{ bg:"#2b2200", border:"#ffd600", text:"#ffd600", badge:"#f9a825" },
  Toxic:          { bg:"#2b0a0a", border:"#ff1744", text:"#ff5252", badge:"#d50000" },
  Ineffective:    { bg:"#1a0a2b", border:"#e040fb", text:"#ce93d8", badge:"#aa00ff" },
  Unknown:        { bg:"#1a1a2b", border:"#607d8b", text:"#90a4ae", badge:"#455a64" },
};
const SEV_DOT = { none:"#00e676", low:"#69f0ae", moderate:"#ffd600", high:"#ff6d00", critical:"#ff1744" };

// ── UI Atoms ──────────────────────────────────────────────────────────────────
function RiskBadge({ label }) {
  const s = RISK_STYLES[label]||RISK_STYLES.Unknown;
  return <span style={{ background:s.badge, color:"#fff", padding:"4px 12px", borderRadius:20, fontSize:12, fontWeight:700, letterSpacing:1, textTransform:"uppercase", fontFamily:"'IBM Plex Mono',monospace" }}>{label}</span>;
}
function SevDot({ severity }) {
  return <span style={{ display:"inline-flex", alignItems:"center", gap:6, fontSize:13, color:"#aaa" }}>
    <span style={{ width:10, height:10, borderRadius:"50%", background:SEV_DOT[severity]||"#607d8b", display:"inline-block" }} />
    {severity?.toUpperCase()}
  </span>;
}
function Section({ title, open, onToggle, children }) {
  return <div style={{ marginBottom:16 }}>
    <button onClick={onToggle} style={{ width:"100%", background:"none", border:"none", color:"#aaa", display:"flex", justifyContent:"space-between", alignItems:"center", padding:"8px 0", cursor:"pointer", fontFamily:"'IBM Plex Mono',monospace", fontSize:12, letterSpacing:1, borderBottom:"1px solid #1e1e2e", marginBottom:12 }}>
      <span>{title.toUpperCase()}</span><span style={{ fontSize:16 }}>{open?"▲":"▼"}</span>
    </button>
    {open && children}
  </div>;
}
function Chip({ label, val }) {
  return <div><div style={{ fontSize:9, color:"#555", fontFamily:"'IBM Plex Mono',monospace" }}>{label}</div><div style={{ fontSize:13, color:"#ccc", fontWeight:600 }}>{val}</div></div>;
}

// ── LLM Explanation via Google Gemini FREE API (in-browser fallback) ─────────
// Get free key at: https://aistudio.google.com/apikey
async function fetchLLMExplanation(result, geminiKey) {
  if (!geminiKey) throw new Error("Please enter your Gemini API key above.");

  const prompt = `You are a clinical pharmacogenomicist. Generate a structured explanation for:

Drug: ${result.drug} | Gene: ${result.pharmacogenomic_profile.primary_gene}
Diplotype: ${result.pharmacogenomic_profile.diplotype} | Phenotype: ${result.pharmacogenomic_profile.phenotype_label}
Risk: ${result.risk_assessment.risk_label} | Severity: ${result.risk_assessment.severity}
Variants: ${result.pharmacogenomic_profile.detected_variants.map(v=>v.name).join(", ")||"None (wildtype)"}

Respond ONLY with a JSON object (no markdown fences, no extra text):
{"summary":"2-3 sentence clinical summary","mechanism":"biochemical mechanism 1-2 sentences","variant_impact":"how detected variants affect metabolism","clinical_context":"1 sentence key clinical scenario"}`;

  const GEMINI_MODEL = "gemini-2.0-flash";
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent?key=${geminiKey}`;

  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      contents: [{ parts: [{ text: prompt }] }],
      generationConfig: { maxOutputTokens: 1024, temperature: 0.2 },
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err?.error?.message || `Gemini API error ${res.status}`);
  }

  const data = await res.json();
  const text = data?.candidates?.[0]?.content?.parts?.[0]?.text || "{}";
  const cleaned = text.replace(/```json|```/g, "").trim();
  try { return JSON.parse(cleaned); }
  catch { return { summary: text, mechanism: "", variant_impact: "", clinical_context: "" }; }
}

// ── Result Card ───────────────────────────────────────────────────────────────
function ResultCard({ result, onClose, geminiKey }) {
  const [exp, setExp] = useState({ profile:true, rec:true, expl:true, json:false });
  const [llm, setLlm] = useState(result.llm_generated_explanation);
  const [loadingLlm, setLoadingLlm] = useState(false);
  const s = RISK_STYLES[result.risk_assessment.risk_label]||RISK_STYLES.Unknown;
  const toggle = k => setExp(p=>({...p,[k]:!p[k]}));
  const jsonStr = JSON.stringify({...result, llm_generated_explanation:llm}, null, 2);

  const doExplain = async () => {
    setLoadingLlm(true);
    try { const e = await fetchLLMExplanation(result, geminiKey); setLlm(e); }
    catch(err) { setLlm({ summary: err.message || "Failed to generate. Check your Gemini API key.", mechanism:"", variant_impact:"", clinical_context:"" }); }
    setLoadingLlm(false);
  };

  return (
    <div style={{ background:"#0e0e14", border:`1px solid ${s.border}`, borderRadius:12, marginBottom:20, overflow:"hidden", boxShadow:`0 0 30px ${s.border}22` }}>
      {/* Header */}
      <div style={{ background:s.bg, padding:"16px 20px", display:"flex", justifyContent:"space-between", alignItems:"center", borderBottom:`1px solid ${s.border}44` }}>
        <div style={{ display:"flex", alignItems:"center", gap:14 }}>
          <div>
            <div style={{ fontFamily:"'IBM Plex Mono',monospace", fontSize:11, color:"#666", marginBottom:4 }}>
              {result.patient_id} · {result.pharmacogenomic_profile.primary_gene}
            </div>
            <div style={{ fontFamily:"'Space Grotesk',sans-serif", fontSize:22, fontWeight:700, color:"#fff" }}>{result.drug}</div>
          </div>
          <RiskBadge label={result.risk_assessment.risk_label} />
        </div>
        <div style={{ textAlign:"right", display:"flex", alignItems:"center", gap:16 }}>
          <div>
            <SevDot severity={result.risk_assessment.severity} />
            <div style={{ fontFamily:"'IBM Plex Mono',monospace", fontSize:11, color:"#555", marginTop:4 }}>
              CONFIDENCE: {(result.risk_assessment.confidence_score*100).toFixed(1)}%
            </div>
          </div>
          <button onClick={onClose} style={{ background:"none", border:"1px solid #333", color:"#666", borderRadius:6, padding:"4px 10px", cursor:"pointer", fontSize:18 }}>×</button>
        </div>
      </div>

      <div style={{ padding:"20px" }}>
        {/* PGx Profile */}
        <Section title="Pharmacogenomic Profile" open={exp.profile} onToggle={()=>toggle("profile")}>
          <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr 1fr", gap:12, marginBottom:16 }}>
            {[["Gene",result.pharmacogenomic_profile.primary_gene],["Diplotype",result.pharmacogenomic_profile.diplotype],["Phenotype",`${result.pharmacogenomic_profile.phenotype} — ${result.pharmacogenomic_profile.phenotype_label}`]].map(([l,v])=>(
              <div key={l} style={{ background:"#13131c", border:"1px solid #222", borderRadius:8, padding:"12px 14px" }}>
                <div style={{ fontSize:10, color:"#555", fontFamily:"'IBM Plex Mono',monospace", marginBottom:4 }}>{l}</div>
                <div style={{ fontSize:14, color:"#ddd", fontWeight:600 }}>{v}</div>
              </div>
            ))}
          </div>
          <div style={{ fontSize:12, color:"#666", fontFamily:"'IBM Plex Mono',monospace", marginBottom:8 }}>DETECTED VARIANTS ({result.pharmacogenomic_profile.detected_variants.length})</div>
          {result.pharmacogenomic_profile.detected_variants.length===0
            ? <div style={{ color:"#555", fontSize:13, fontStyle:"italic" }}>No pharmacogenomic variants detected — wildtype (*1/*1) assumed</div>
            : result.pharmacogenomic_profile.detected_variants.map((v,i)=>(
              <div key={i} style={{ background:"#0a0a12", border:"1px solid #1e1e2e", borderRadius:6, padding:"10px 14px", marginBottom:8, display:"flex", gap:20, flexWrap:"wrap" }}>
                <Chip label="rsID" val={v.rsid} />
                <Chip label="Star Allele" val={v.star_allele} />
                <Chip label="Effect" val={v.effect} />
                <Chip label="Variant" val={v.name} />
                {v.chromosome && <Chip label="Locus" val={`${v.chromosome}:${v.position}`} />}
              </div>
            ))
          }
        </Section>

        {/* Recommendation */}
        <Section title="Clinical Recommendation (CPIC)" open={exp.rec} onToggle={()=>toggle("rec")}>
          <div style={{ background:s.bg, border:`1px solid ${s.border}44`, borderRadius:8, padding:16, marginBottom:12 }}>
            <p style={{ color:"#ddd", margin:0, lineHeight:1.7, fontSize:14 }}>{result.clinical_recommendation.action}</p>
          </div>
          <a href={result.clinical_recommendation.cpic_guideline} target="_blank" rel="noopener noreferrer"
             style={{ color:"#42a5f5", fontSize:12, fontFamily:"'IBM Plex Mono',monospace", textDecoration:"none" }}>
            📎 CPIC Guideline →
          </a>
          <span style={{ marginLeft:16, fontSize:12, color:"#555" }}>
            Monitoring required: {result.clinical_recommendation.monitoring_required?"Yes":"No"}
          </span>
        </Section>

        {/* LLM Explanation */}
        <Section title="AI Clinical Explanation (LLM)" open={exp.expl} onToggle={()=>toggle("expl")}>
          {!llm
            ? <button onClick={doExplain} disabled={loadingLlm} style={{ background:"linear-gradient(135deg,#1a237e,#283593)", border:"1px solid #3949ab", color:"#90caf9", padding:"10px 20px", borderRadius:8, cursor:loadingLlm?"wait":"pointer", fontSize:13, fontFamily:"'IBM Plex Mono',monospace" }}>
                {loadingLlm?"⏳ Generating explanation...":"✦ Generate AI Clinical Explanation"}
              </button>
            : <div style={{ display:"flex", flexDirection:"column", gap:10 }}>
                {[["Summary",llm.summary],["Biological Mechanism",llm.mechanism],["Variant Impact",llm.variant_impact],["Clinical Context",llm.clinical_context]].map(([l,t])=>t?(
                  <div key={l} style={{ background:"#0d1117", border:"1px solid #1e2a3a", borderRadius:8, padding:"12px 14px" }}>
                    <div style={{ fontSize:10, color:"#4a6fa5", fontFamily:"'IBM Plex Mono',monospace", marginBottom:6 }}>{l.toUpperCase()}</div>
                    <p style={{ color:"#cdd9e5", margin:0, fontSize:14, lineHeight:1.7 }}>{t}</p>
                  </div>
                ):null)}
              </div>
          }
        </Section>

        {/* JSON */}
        <Section title="JSON Output (Schema Compliant)" open={exp.json} onToggle={()=>toggle("json")}>
          <div style={{ position:"relative" }}>
            <pre style={{ background:"#080810", border:"1px solid #1a1a2e", borderRadius:8, padding:16, color:"#7ec8e3", fontSize:11, overflow:"auto", maxHeight:300, fontFamily:"'IBM Plex Mono',monospace", margin:0 }}>{jsonStr}</pre>
            <button onClick={()=>navigator.clipboard.writeText(jsonStr)} style={{ position:"absolute", top:10, right:10, background:"#1a1a2e", border:"1px solid #333", color:"#aaa", padding:"4px 10px", borderRadius:5, cursor:"pointer", fontSize:11 }}>Copy</button>
          </div>
          <button onClick={()=>{ const b=new Blob([jsonStr],{type:"application/json"}); const a=document.createElement("a"); a.href=URL.createObjectURL(b); a.download=`pharma_guard_${result.patient_id}_${result.drug}.json`; a.click(); }} style={{ marginTop:10, background:"#0d2b1a", border:"1px solid #00e676", color:"#00e676", padding:"8px 16px", borderRadius:6, cursor:"pointer", fontSize:12, fontFamily:"'IBM Plex Mono',monospace" }}>
            ⬇ Download JSON
          </button>
        </Section>

        {/* Quality Metrics */}
        <div style={{ display:"flex", gap:16, marginTop:8 }}>
          {[
            ["VCF Parse", result.quality_metrics.vcf_parsing_success?"✓ OK":"✗ Failed"],
            ["Total Variants", result.quality_metrics.variants_detected],
            ["PGx Matches", result.quality_metrics.gene_variants_matched],
            ["Engine", result.quality_metrics.analysis_version],
          ].map(([l,v])=>(
            <div key={l} style={{ background:"#0d0d18", border:"1px solid #1e1e2e", borderRadius:6, padding:"6px 12px" }}>
              <div style={{ fontSize:9, color:"#444", fontFamily:"'IBM Plex Mono',monospace" }}>{l}</div>
              <div style={{ fontSize:12, color:"#666" }}>{v}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ── Main App ──────────────────────────────────────────────────────────────────
const SUPPORTED_DRUGS = ["CODEINE","WARFARIN","CLOPIDOGREL","SIMVASTATIN","AZATHIOPRINE","FLUOROURACIL"];

export default function PharmaGuard() {
  const [vcfFile, setVcfFile]           = useState(null);
  const [vcfText, setVcfText]           = useState(null);
  const [selectedDrugs, setSelectedDrugs] = useState([]);
  const [drugInput, setDrugInput]       = useState("");
  const [generateExpl, setGenerateExpl] = useState(false);
  const [geminiKey, setGeminiKey]       = useState("");
  const [results, setResults]           = useState([]);
  const [loading, setLoading]           = useState(false);
  const [error, setError]               = useState(null);
  const [mode, setMode]                 = useState("backend"); // "backend" | "client"
  const [backendStatus, setBackendStatus] = useState(null);    // null | "ok" | "down"
  const [dragging, setDragging]         = useState(false);
  const [analysisId, setAnalysisId]     = useState(null);
  const fileRef = useRef();

  // Check backend on mount
  const checkBackend = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/health`, { signal: AbortSignal.timeout(3000) });
      setBackendStatus(res.ok ? "ok" : "down");
    } catch { setBackendStatus("down"); }
  }, []);

  // Trigger backend check once
  useState(() => { checkBackend(); }, []);

  const handleFile = file => {
    if (!file) return;
    if (!file.name.endsWith(".vcf")) { setError("Invalid format. Please upload a .vcf file."); return; }
    if (file.size > 5*1024*1024) { setError("File exceeds 5 MB limit."); return; }
    setError(null); setVcfFile(file);
    const reader = new FileReader(); reader.onload = e => setVcfText(e.target.result); reader.readAsText(file);
  };

  const parsedDrugInput = drugInput.split(",").map(d=>d.trim().toUpperCase()).filter(d=>d&&SUPPORTED_DRUGS.includes(d));
  const allDrugs = [...new Set([...selectedDrugs,...parsedDrugInput])];

  const analyze = async () => {
    if (!vcfFile) { setError("Please upload a VCF file."); return; }
    if (allDrugs.length===0) { setError("Please select at least one drug."); return; }
    setLoading(true); setError(null); setResults([]);

    try {
      if (mode==="backend" && backendStatus==="ok") {
        // Use FastAPI backend
        const data = await callAnalyzeAPI({ vcfFile, drugs:allDrugs, generateExplanation:generateExpl, apiKey:geminiKey||undefined });
        setResults(data.results||[]);
        setAnalysisId(data.analysis_id);
      } else {
        // Client-side fallback
        if (!vcfText) throw new Error("Could not read VCF file.");
        const res = analyzeClientSide(allDrugs, vcfText);
        setResults(res);
        setAnalysisId(null);
      }
    } catch (e) {
      setError(e.message||"Analysis failed. Check VCF file and try again.");
    }
    setLoading(false);
  };

  return (
    <div style={{ minHeight:"100vh", background:"#08080f", color:"#e0e0e0", fontFamily:"'Space Grotesk',sans-serif" }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=Space+Grotesk:wght@400;600;700&display=swap');
        *{box-sizing:border-box}
        ::-webkit-scrollbar{width:6px;height:6px}
        ::-webkit-scrollbar-track{background:#0d0d1a}
        ::-webkit-scrollbar-thumb{background:#2a2a3e;border-radius:3px}
        .drug-btn{transition:all 0.15s}
        .drug-btn:hover{filter:brightness(1.3)}
        @keyframes pulse{0%,100%{opacity:1}50%{opacity:0.5}}
      `}</style>

      {/* Header */}
      <div style={{ background:"#0d0d18", borderBottom:"1px solid #1a1a2e", padding:"16px 32px", display:"flex", alignItems:"center", gap:16 }}>
        <div style={{ width:40, height:40, borderRadius:10, background:"linear-gradient(135deg,#00e676,#00bfa5)", display:"flex", alignItems:"center", justifyContent:"center", fontSize:20 }}>⚕</div>
        <div>
          <div style={{ fontSize:22, fontWeight:700, letterSpacing:-0.5 }}>PharmaGuard</div>
          <div style={{ fontSize:11, color:"#555", fontFamily:"'IBM Plex Mono',monospace" }}>PHARMACOGENOMIC RISK PREDICTION SYSTEM · RIFT 2026</div>
        </div>
        {/* Backend status pill */}
        <div style={{ marginLeft:"auto", display:"flex", alignItems:"center", gap:12 }}>
          <div style={{ display:"flex", alignItems:"center", gap:6, background:"#0d0d18", border:`1px solid ${backendStatus==="ok"?"#00e676":backendStatus==="down"?"#ff1744":"#333"}`, borderRadius:20, padding:"4px 12px" }}>
            <span style={{ width:7, height:7, borderRadius:"50%", background:backendStatus==="ok"?"#00e676":backendStatus==="down"?"#ff1744":"#666" }} />
            <span style={{ fontSize:11, color:"#666", fontFamily:"'IBM Plex Mono',monospace" }}>
              {backendStatus==="ok"?"API ONLINE":backendStatus==="down"?"API OFFLINE":"API..."}
            </span>
          </div>
          <button onClick={checkBackend} style={{ background:"none", border:"1px solid #1e1e2e", color:"#555", borderRadius:6, padding:"4px 8px", cursor:"pointer", fontSize:11 }}>↺</button>
        </div>
      </div>

      <div style={{ maxWidth:980, margin:"0 auto", padding:"32px 24px" }}>

        {/* Mode toggle */}
        <div style={{ display:"flex", gap:8, marginBottom:20 }}>
          {[["backend","🖥 Backend API (FastAPI)"],["client","⚡ Client-side (offline)"]].map(([m,l])=>(
            <button key={m} onClick={()=>setMode(m)} className="drug-btn" style={{ background:mode===m?"#1a237e":"#0d0d18", border:`1px solid ${mode===m?"#3949ab":"#1e1e2e"}`, color:mode===m?"#90caf9":"#555", padding:"6px 16px", borderRadius:6, cursor:"pointer", fontSize:12, fontFamily:"'IBM Plex Mono',monospace" }}>{l}</button>
          ))}
          {mode==="backend" && backendStatus==="down" && (
            <span style={{ fontSize:11, color:"#ff5252", alignSelf:"center", fontFamily:"'IBM Plex Mono',monospace" }}>
              ⚠ Backend unreachable — start server at {API_BASE} or switch to client mode
            </span>
          )}
        </div>

        {/* Input grid */}
        <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:20, marginBottom:20 }}>
          {/* VCF Upload */}
          <div>
            <label style={{ fontSize:11, color:"#666", fontFamily:"'IBM Plex Mono',monospace", display:"block", marginBottom:8 }}>VCF FILE UPLOAD (≤5MB · VCF v4.2)</label>
            <div onDragOver={e=>{e.preventDefault();setDragging(true)}} onDragLeave={()=>setDragging(false)}
              onDrop={e=>{e.preventDefault();setDragging(false);handleFile(e.dataTransfer.files[0])}}
              onClick={()=>fileRef.current.click()}
              style={{ border:`2px dashed ${dragging?"#00e676":vcfFile?"#00bfa5":"#1e1e2e"}`, borderRadius:10, padding:"28px 20px", textAlign:"center", cursor:"pointer", background:dragging?"#0d2b1a":"#0d0d18", transition:"all 0.2s", minHeight:120, display:"flex", flexDirection:"column", alignItems:"center", justifyContent:"center" }}>
              <input ref={fileRef} type="file" accept=".vcf" style={{ display:"none" }} onChange={e=>handleFile(e.target.files[0])} />
              {vcfFile
                ? <><div style={{ fontSize:28, marginBottom:8 }}>✓</div><div style={{ color:"#00e676", fontWeight:600, fontSize:14 }}>{vcfFile.name}</div><div style={{ color:"#555", fontSize:11, fontFamily:"'IBM Plex Mono',monospace", marginTop:4 }}>{(vcfFile.size/1024).toFixed(1)} KB</div></>
                : <><div style={{ fontSize:28, marginBottom:8, opacity:0.4 }}>📂</div><div style={{ color:"#555", fontSize:13 }}>Drag & drop or click to upload</div><div style={{ color:"#333", fontSize:11, fontFamily:"'IBM Plex Mono',monospace", marginTop:4 }}>.vcf format · VCF v4.2</div></>
              }
            </div>
          </div>

          {/* Drug selection */}
          <div>
            <label style={{ fontSize:11, color:"#666", fontFamily:"'IBM Plex Mono',monospace", display:"block", marginBottom:8 }}>SELECT DRUGS</label>
            <div style={{ display:"flex", flexWrap:"wrap", gap:8, marginBottom:12 }}>
              {SUPPORTED_DRUGS.map(drug=>{
                const sel = selectedDrugs.includes(drug);
                return <button key={drug} className="drug-btn" onClick={()=>setSelectedDrugs(prev=>sel?prev.filter(d=>d!==drug):[...prev,drug])} style={{ background:sel?"#00c853":"#0d0d18", border:`1px solid ${sel?"#00e676":"#1e1e2e"}`, color:sel?"#fff":"#666", padding:"6px 14px", borderRadius:20, cursor:"pointer", fontSize:12, fontFamily:"'IBM Plex Mono',monospace", fontWeight:sel?700:400 }}>{drug}</button>;
              })}
            </div>
            <input value={drugInput} onChange={e=>setDrugInput(e.target.value)} placeholder="Or type: CODEINE, WARFARIN..." style={{ width:"100%", background:"#0d0d18", border:"1px solid #1e1e2e", color:"#ccc", padding:"10px 14px", borderRadius:8, fontSize:12, fontFamily:"'IBM Plex Mono',monospace", outline:"none" }} />
            {parsedDrugInput.length>0 && <div style={{ fontSize:11, color:"#555", marginTop:6, fontFamily:"'IBM Plex Mono',monospace" }}>Recognized: {parsedDrugInput.join(", ")}</div>}

            {/* LLM toggle */}
            <div style={{ marginTop:14, display:"flex", alignItems:"center", gap:10 }}>
              <input type="checkbox" id="expl" checked={generateExpl} onChange={e=>setGenerateExpl(e.target.checked)} style={{ accentColor:"#00e676" }} />
              <label htmlFor="expl" style={{ fontSize:12, color:"#888", cursor:"pointer" }}>Generate LLM clinical explanation</label>
            </div>
            {generateExpl && (
              <input value={geminiKey} onChange={e=>setGeminiKey(e.target.value)} placeholder="Gemini API key — get free at aistudio.google.com/apikey" style={{ width:"100%", marginTop:8, background:"#0d0d18", border:"1px solid #1e1e2e", color:"#ccc", padding:"8px 12px", borderRadius:8, fontSize:11, fontFamily:"'IBM Plex Mono',monospace", outline:"none" }} />
            )}
          </div>
        </div>

        {/* Analyze button */}
        <button onClick={analyze} disabled={loading} style={{ width:"100%", background:loading?"#0d2b1a":"linear-gradient(135deg,#00c853,#00bfa5)", border:"none", color:loading?"#00e676":"#001a0d", padding:"14px", borderRadius:10, fontSize:15, fontWeight:700, cursor:loading?"wait":"pointer", marginBottom:20, fontFamily:"'Space Grotesk',sans-serif", letterSpacing:0.5, animation:loading?"pulse 1.5s infinite":"none" }}>
          {loading?"⏳ Analyzing Genetic Profile...":`⚕ Analyze Pharmacogenomic Risk${allDrugs.length>0?` (${allDrugs.length} drug${allDrugs.length>1?"s":""})`:""}${mode==="backend"?" via API":" (client)"}`}
        </button>

        {/* Analysis ID */}
        {analysisId && <div style={{ fontSize:11, color:"#333", fontFamily:"'IBM Plex Mono',monospace", marginBottom:16, textAlign:"center" }}>Analysis ID: {analysisId}</div>}

        {/* Error */}
        {error && <div style={{ background:"#2b0a0a", border:"1px solid #ff1744", borderRadius:8, padding:"12px 16px", marginBottom:20, color:"#ff5252", fontSize:13 }}>⚠ {error}</div>}

        {/* Results */}
        {results.map((result,i)=>(
          <ResultCard key={`${result.drug}-${i}`} result={result} geminiKey={geminiKey} onClose={()=>setResults(prev=>prev.filter((_,j)=>j!==i))} />
        ))}

        {/* Empty state */}
        {results.length===0 && !loading && (
          <div style={{ textAlign:"center", color:"#222", padding:"60px 0", fontFamily:"'IBM Plex Mono',monospace", fontSize:12 }}>
            <div style={{ fontSize:40, marginBottom:16, opacity:0.3 }}>⚕</div>
            <div>Upload a VCF file and select drugs to begin pharmacogenomic analysis</div>
            <div style={{ marginTop:8 }}>Genes: CYP2D6 · CYP2C19 · CYP2C9 · SLCO1B1 · TPMT · DPYD</div>
          </div>
        )}
      </div>
    </div>
  );
}
