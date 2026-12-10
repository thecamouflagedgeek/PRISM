// Cross-applicant duplicate review and PDF metadata indicators (PRISM-Deployment).
// Both are manual-review signals: they never change the cash-flow index and are not proof of fraud.
export default function EvidenceIntegrityReview({ cross, authenticity }) {
  if (!cross && !(authenticity && authenticity.length)) return null;
  const flags = cross?.flags || [];
  return <section className="assessment-panel evidence-integrity-review" aria-label="Evidence integrity review">
    <div className="assessment-eyebrow">Manual-review signals · not proof of fraud · not used in the score</div>
    <h2>Evidence integrity review</h2>
    {cross && <>
      <h3>Other applications on this PRISM system</h3>
      <p><strong>{String(cross.status || "NOT_AVAILABLE").replaceAll("_", " ")}</strong> · {cross.documents_compared ?? 0} document(s) and {cross.account_tokens_compared ?? 0} account reference(s) compared.</p>
      {flags.length ? <ul>{flags.map(flag => <li key={flag.code}><strong>{flag.severity}</strong> · {flag.message}</li>)}</ul>
        : <p>No identical documents, shared bank accounts or multiple recent applications were found.</p>}
      <details><summary>Limitations</summary><ul>{(cross.limitations || []).map(item => <li key={item}>{item}</li>)}</ul></details>
    </>}
    {!!authenticity?.length && <>
      <h3>PDF metadata indicators</h3>
      {authenticity.map((doc, index) => <article className="action-step" key={doc.document_id ?? index}>
        <p>Document {doc.document_id ?? index + 1}: <strong>{String(doc.status || "NOT_REVIEWABLE").replaceAll("_", " ")}</strong></p>
        {doc.indicators?.length ? <ul>{doc.indicators.map(item => <li key={item.code}>{item.detail} ({item.severity.toLowerCase()})</li>)}</ul>
          : <p>No metadata indicators.</p>}
      </article>)}
      <small>Metadata can be rewritten legitimately (for example by print-to-PDF). Pixel-level forensics are not implemented.</small>
    </>}
  </section>;
}
