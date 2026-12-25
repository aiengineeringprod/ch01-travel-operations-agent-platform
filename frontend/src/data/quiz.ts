export interface QuizQuestion {
  id: string;
  prompt: string;
  options: [string, string, string, string];
  /** Index (0-3) of the correct option. */
  answer: number;
  explanation: string;
}

export const QUIZ: QuizQuestion[] = [
  {
    id: 'q-approval-single-use',
    prompt: 'Why is an approval token single use?',
    options: [
      'So the token can be shared between travelers in one tenant',
      'So a copied or replayed token cannot authorize the same booking or amount twice',
      'So the token never expires',
      'So the frontend can cache it in localStorage',
    ],
    answer: 1,
    explanation: 'The token is bound to one action and amount and is consumed on first use, so a leaked copy cannot repeat the booking.',
  },
  {
    id: 'q-unknown-outcome',
    prompt: 'What does UNKNOWN_OUTCOME mean?',
    options: [
      'The supplier definitely rejected the booking',
      'The booking succeeded but the price is unknown',
      'The request was sent but the system cannot confirm whether the supplier applied it',
      'The trip was never planned',
    ],
    answer: 2,
    explanation: 'Timeouts and lost responses leave the outcome open. The operation must be reconciled, not blindly retried, to avoid a double booking.',
  },
  {
    id: 'q-kb-served-by-app',
    prompt: 'Why is the Knowledge Base served from the React app rather than from the backend?',
    options: [
      'Because the backend cannot serve static text',
      'Because the glossary and guide are teaching material that should not depend on the API being up',
      'Because the Knowledge Base contains live supplier prices',
      'Because nginx requires it',
    ],
    answer: 1,
    explanation: 'Teaching content ships with the frontend build, so learners can study even while the backend is down. Only the API reference reads the live OpenAPI document.',
  },
  {
    id: 'q-which-agent-success',
    prompt: 'Which agent may claim that a booking succeeded?',
    options: [
      'The comms agent, because it writes the traveler notification',
      'The intent agent, because it parsed the request',
      'Only the booking verification step, after the supplier confirmation is checked and recorded',
      'The planner agent, because it chose the option',
    ],
    answer: 2,
    explanation: 'A status such as succeeded must come from verified supplier confirmation in the ledger. Narrative agents may describe it but cannot assert it.',
  },
  {
    id: 'q-retrieved-as-data',
    prompt: 'Why is retrieved supplier text treated as data rather than instructions?',
    options: [
      'Because it is always in English',
      'Because it is shorter than a prompt',
      'Because a supplier page or document may contain prompt injection that tries to change the agent behaviour',
      'Because the database forbids long text',
    ],
    answer: 2,
    explanation: 'Retrieved text is quoted and rendered as plain text. Instructions come only from the system and the user, so injected text cannot change policy or tools.',
  },
  {
    id: 'q-minor-units',
    prompt: 'Why is money stored as integer minor units such as cents?',
    options: [
      'Because integers are faster to display in CSS',
      'Because floating-point arithmetic can round money incorrectly',
      'Because currencies have no decimal places',
      'Because Intl.NumberFormat requires integers',
    ],
    answer: 1,
    explanation: 'Binary floating point cannot exactly represent values like 0.10, so sums drift. Integer minor units keep totals exact and convert to text only for display.',
  },
  {
    id: 'q-policy-gate',
    prompt: 'Where should a policy violation be enforced for a booking?',
    options: [
      'Only in the React form, by hiding the button',
      'In the backend tool path, before any supplier call, with the decision written to audit',
      'Only in the planner prompt',
      'After the booking, as a warning email',
    ],
    answer: 1,
    explanation: 'UI hiding is a convenience. The backend must refuse the action and record the decision, because any client can call the API directly.',
  },
  {
    id: 'q-live-suppliers',
    prompt: 'Which statement describes what this project does with suppliers?',
    options: [
      'It books real flights on live supplier systems in production',
      'It contacts live suppliers only on weekends',
      'It uses deterministic sandbox fixtures and never contacts live suppliers or takes real payments',
      'It charges a test card through a live payment gateway',
    ],
    answer: 2,
    explanation: 'The project is a teaching platform. Fixtures make results repeatable and keep real money and real suppliers out of scope.',
  },
];
