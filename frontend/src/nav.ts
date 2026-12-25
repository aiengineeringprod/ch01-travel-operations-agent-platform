export interface NavItem {
  to: string;
  label: string;
}

/** Domain menu, in the required order. Trip Detail (/trips/:id) is a sub-route. */
export const DOMAIN_NAV: NavItem[] = [
  { to: '/', label: 'Dashboard' },
  { to: '/requests', label: 'Trip Requests' },
  { to: '/approvals', label: 'Approvals' },
  { to: '/operations', label: 'Operations' },
  { to: '/disruptions', label: 'Disruptions' },
  { to: '/audit', label: 'Audit' },
  { to: '/ingestion', label: 'Ingestion' },
];

/** Knowledge Base sub-menu, in the required order. The quiz must stay last. */
export const KB_NAV: NavItem[] = [
  { to: '/kb/glossary', label: 'Term glossary' },
  { to: '/kb/about', label: 'About this Project' },
  { to: '/kb/tools', label: 'Tools & Frameworks' },
  { to: '/kb/code', label: 'Explain the Code' },
  { to: '/kb/api', label: 'API Reference' },
  { to: '/kb/quiz', label: 'Check My Understanding' },
];
