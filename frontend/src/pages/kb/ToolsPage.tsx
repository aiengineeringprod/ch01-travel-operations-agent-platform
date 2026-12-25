import { PageHeader } from '../../components/PageHeader';
import { TOOLS } from '../../data/tools';

export function ToolsPage() {
  return (
    <>
      <PageHeader title="Tools & Frameworks" subtitle="What each technology does in this project and why it was chosen." />
      <div className="table-wrap">
        <table className="data-table">
          <caption className="visually-hidden">Tools and frameworks</caption>
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">Version</th>
              <th scope="col">Role</th>
              <th scope="col">Why</th>
            </tr>
          </thead>
          <tbody>
            {TOOLS.map((t) => (
              <tr key={t.name}>
                <td>{t.name}</td>
                <td><code>{t.version}</code></td>
                <td>{t.role}</td>
                <td>{t.why}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
