import { useState } from 'react';
import { PageHeader } from '../../components/PageHeader';
import { QUIZ } from '../../data/quiz';

type Phase = 'answering' | 'finished';

export function QuizPage() {
  const [index, setIndex] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const [phase, setPhase] = useState<Phase>('answering');
  const [results, setResults] = useState<boolean[]>([]);

  const question = QUIZ[index];
  const answered = selected !== null;

  function choose(optionIndex: number) {
    if (answered) return;
    setSelected(optionIndex);
    const correct = optionIndex === question.answer;
    if (correct) setScore((s) => s + 1);
    setResults((r) => [...r, correct]);
  }

  function next() {
    if (index + 1 >= QUIZ.length) {
      setPhase('finished');
    } else {
      setIndex(index + 1);
      setSelected(null);
    }
  }

  function restart() {
    setIndex(0);
    setSelected(null);
    setScore(0);
    setResults([]);
    setPhase('answering');
  }

  if (phase === 'finished') {
    return (
      <>
        <PageHeader title="Check My Understanding" />
        <section className="card result" aria-labelledby="final-heading">
          <h2 id="final-heading">Final score</h2>
          <p className="score" data-testid="final-score">
            {score} of {QUIZ.length} correct
          </p>
          <ol className="summary-list">
            {QUIZ.map((q, i) => (
              <li key={q.id} className={results[i] ? 'right' : 'wrong'}>
                <span>{results[i] ? 'Correct' : 'Review'}:</span> {q.prompt}
              </li>
            ))}
          </ol>
          <p className="muted small">
            Review the Term glossary and Explain the Code pages for any question you missed.
          </p>
          <button type="button" className="btn btn-primary" onClick={restart}>Try again</button>
        </section>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Check My Understanding" subtitle={`Question ${index + 1} of ${QUIZ.length}`} />
      <section className="card quiz" aria-labelledby="question-text">
        <h2 id="question-text">{question.prompt}</h2>
        <div role="radiogroup" aria-labelledby="question-text" className="quiz-options">
          {question.options.map((opt, i) => {
            const isCorrect = answered && i === question.answer;
            const isWrong = answered && i === selected && i !== question.answer;
            return (
              <button
                key={opt}
                type="button"
                role="radio"
                aria-checked={selected === i}
                className={`quiz-option${isCorrect ? ' correct' : ''}${isWrong ? ' wrong' : ''}`}
                onClick={() => choose(i)}
                disabled={answered}
              >
                {opt}
              </button>
            );
          })}
        </div>
        {answered && (
          <div className={`feedback ${selected === question.answer ? 'good' : 'bad'}`} role="status">
            <strong>{selected === question.answer ? 'Correct.' : 'Not quite.'}</strong> {question.explanation}
          </div>
        )}
        <div className="quiz-nav">
          <span className="small muted">Score so far: {score}</span>
          <button type="button" className="btn btn-primary" disabled={!answered} onClick={next}>
            {index + 1 >= QUIZ.length ? 'See final score' : 'Next'}
          </button>
        </div>
      </section>
    </>
  );
}
