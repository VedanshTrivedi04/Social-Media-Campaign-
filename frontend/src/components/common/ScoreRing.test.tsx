import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ScoreRing } from './ScoreRing';

describe('ScoreRing', () => {
  it('renders green for >= 80, amber for 60-79, red for < 60', () => {
    const { rerender } = render(<ScoreRing score={88} />);
    expect(screen.getByText('88')).toHaveClass('text-success');

    rerender(<ScoreRing score={70} />);
    expect(screen.getByText('70')).toHaveClass('text-warning');

    rerender(<ScoreRing score={45} />);
    expect(screen.getByText('45')).toHaveClass('text-danger');
  });
});
