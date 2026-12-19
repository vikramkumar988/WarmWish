import { forwardRef } from 'react';
import { Link } from 'react-router-dom';

export function Card({ className = '', children, ...props }) { return <section className={`card ${className}`} {...props}>{children}</section>; }

export const Button = forwardRef(function Button({ as: Element = 'button', variant = 'primary', className = '', children, ...props }, ref) {
  return <Element ref={ref} className={`button button-${variant} ${className}`} {...props}>{children}</Element>;
});

export function Input({ label, id, hint, ...props }) {
  return <label className="field" htmlFor={id}><span>{label}</span><input id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...props} />{hint && <small id={`${id}-hint`}>{hint}</small>}</label>;
}

export function StatusBadge({ status = 'OPEN' }) { return <span className={`status-badge status-${status.toLowerCase()}`}>{status.replaceAll('_', ' ')}</span>; }

export function Stepper({ status = 'OPEN' }) {
  const steps = ['OPEN', 'DRAWN', 'REVEALING', 'COMPLETED'];
  const activeIndex = steps.indexOf(status);
  return <ol className="stepper" aria-label={`Group status: ${status}`}>
    {steps.map((step, index) => <li key={step} className={index <= activeIndex ? 'is-active' : ''}><span>{index + 1}</span><small>{step[0] + step.slice(1).toLowerCase()}</small></li>)}
  </ol>;
}

export function Spinner({ label = 'Loading' }) { return <span className="spinner-wrap" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" /><span>{label}</span></span>; }
export function ErrorState({ title = 'That didn’t work', message, onRetry }) { return <div className="state-panel" role="alert"><h2>{title}</h2><p>{message || 'Please try again.'}</p>{onRetry && <Button onClick={onRetry}>Try again</Button>}</div>; }
export function EmptyState({ title, children }) { return <div className="state-panel" role="status"><span className="empty-mark" aria-hidden="true">✦</span><h2>{title}</h2><p>{children}</p></div>; }

export function Modal({ title, children, onClose }) { return <div className="modal-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) onClose?.(); }}><section className="modal" role="dialog" aria-modal="true" aria-label={title}><button className="modal-close" type="button" aria-label="Close" onClick={onClose}>×</button><h2>{title}</h2>{children}</section></div>; }

export function Toast({ children, role = 'status' }) { return <div className="toast" role={role}>{children}</div>; }

export function SnowFall() {
  return <div className="snowfall" aria-hidden="true">{Array.from({ length: 18 }, (_, index) => <i key={index} style={{ '--x': `${(index * 47 + 7) % 100}%`, '--delay': `${(index % 9) * -1.8}s`, '--duration': `${11 + (index % 7)}s`, '--size': `${3 + (index % 4)}px` }} />)}</div>;
}

export function GiftBox({ onOpen, opened = false }) {
  return <button className={`interactive-gift ${opened ? 'opened' : ''}`} type="button" onClick={onOpen} aria-label={opened ? 'Gift opened' : 'Tap to reveal your gift match'} disabled={opened}>
    <span className="interactive-bow"><i /><i /></span><span className="interactive-lid" /><span className="interactive-box"><i /><i /></span><span className="gift-action-label">{opened ? 'Your surprise' : 'Tap to reveal'}</span>
  </button>;
}

export { Link };
