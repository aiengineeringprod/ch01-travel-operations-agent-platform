import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { QuizPage } from '../src/pages/kb/QuizPage';
import { QUIZ } from '../src/data/quiz';

describe('quiz data', () => {
  it('has at least 7 questions with 4 options and a valid answer index', () => {
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
    for (const q of QUIZ) {
      expect(q.options).toHaveLength(4);
      expect(q.answer).toBeGreaterThanOrEqual(0);
      expect(q.answer).toBeLessThanOrEqual(3);
      expect(q.explanation.length).toBeGreaterThan(0);
    }
  });
});

describe('quiz page', () => {
  it('shows immediate feedback after an answer and a final score at the end', () => {
    render(
      <MemoryRouter>
        <QuizPage />
      </MemoryRouter>,
    );

    // First question: pick a wrong option (index 0 unless it is the answer).
    const first = QUIZ[0];
    const wrongIndex = first.answer === 0 ? 1 : 0;
    fireEvent.click(screen.getByText(first.options[wrongIndex]));
    expect(screen.getByText('Not quite.')).toBeTruthy();
    expect(screen.getByText(first.explanation)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Next' }));

    // Remaining questions: answer all correctly.
    for (let i = 1; i < QUIZ.length; i++) {
      const q = QUIZ[i];
      fireEvent.click(screen.getByText(q.options[q.answer]));
      expect(screen.getByText('Correct.')).toBeTruthy();
      const label = i + 1 === QUIZ.length ? 'See final score' : 'Next';
      fireEvent.click(screen.getByRole('button', { name: label }));
    }

    expect(screen.getByTestId('final-score').textContent).toBe(`${QUIZ.length - 1} of ${QUIZ.length} correct`);
  });
});
