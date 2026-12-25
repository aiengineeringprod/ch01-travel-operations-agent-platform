import { useMemo, useState } from 'react';
import { GLOSSARY } from '../../data/glossary';
import { PageHeader } from '../../components/PageHeader';

export function filterGlossary(query: string) {
  const q = query.trim().toLowerCase();
  if (!q) return GLOSSARY;
  return GLOSSARY.filter((t) => t.term.toLowerCase().includes(q) || t.definition.toLowerCase().includes(q));
}

export function GlossaryPage() {
  const [query, setQuery] = useState('');
  const items = useMemo(() => filterGlossary(query), [query]);
  return (
    <>
      <PageHeader title="Term glossary" subtitle={`${GLOSSARY.length} domain and agentic terms, each in plain language.`} />
      <div className="field">
        <label htmlFor="glossary-search">Search terms and definitions</label>
        <input id="glossary-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <p className="small muted" aria-live="polite">{items.length} shown</p>
      <dl className="glossary">
        {items.map((t) => (
          <div key={t.term} className="glossary-item card">
            <dt>{t.term}</dt>
            <dd>{t.definition}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
