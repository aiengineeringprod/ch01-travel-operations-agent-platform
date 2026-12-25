import { PageHeader } from '../../components/PageHeader';
import { CODE_EXCERPTS, FOLDER_MAP, REQUEST_FLOW } from '../../data/code-excerpts';

export function CodePage() {
  return (
    <>
      <PageHeader title="Explain the Code" subtitle="A guided tour of the key files, with excerpts copied verbatim." />
      <section className="card" aria-labelledby="folder-heading">
        <h2 id="folder-heading">Folder map</h2>
        <ul className="folder-map">
          {FOLDER_MAP.map((f) => (
            <li key={f.path}><code>{f.path}</code> <span className="muted">{f.purpose}</span></li>
          ))}
        </ul>
      </section>
      <section className="card" aria-labelledby="flow-heading">
        <h2 id="flow-heading">Request flow</h2>
        <ol className="flow-list">
          {REQUEST_FLOW.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="excerpts-heading">
        <h2 id="excerpts-heading">Code excerpts</h2>
        {CODE_EXCERPTS.map((ex) => (
          <article key={ex.id} className="card excerpt">
            <h3>{ex.title}</h3>
            <p className="file-path"><code>{ex.file}</code></p>
            <pre className="code-block"><code>{ex.snippet || '// Excerpt pending'}</code></pre>
            <p><strong>What it does:</strong> {ex.explanation}</p>
            <p><strong>Why it matters:</strong> {ex.why}</p>
          </article>
        ))}
      </section>
    </>
  );
}
