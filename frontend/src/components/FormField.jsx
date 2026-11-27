import { useId } from 'react'

/**
 * Labelled input with inline validation messaging.
 *
 * `error` renders red and marks the input invalid for screen readers;
 * `hint` is neutral help text; `success` is a green confirmation.
 */
export default function FormField({
  label,
  name,
  type = 'text',
  value,
  onChange,
  onBlur,
  error,
  hint,
  success,
  autoComplete,
  placeholder,
  inputMode,
  required = false,
  disabled = false,
  maxLength,
}) {
  const id = useId()
  const messageId = `${id}-message`
  const message = error || success || hint

  const messageClass = error
    ? 'field-hint field-hint--err'
    : success
      ? 'field-hint field-hint--ok'
      : 'field-hint'

  return (
    <div className="field">
      <label className="field-label" htmlFor={id}>
        {label}
        {required && (
          <span aria-hidden="true" className="muted">
            {' '}
            *
          </span>
        )}
      </label>
      <input
        id={id}
        className="field-input"
        name={name}
        type={type}
        value={value}
        onChange={onChange}
        onBlur={onBlur}
        autoComplete={autoComplete}
        placeholder={placeholder}
        inputMode={inputMode}
        required={required}
        disabled={disabled}
        maxLength={maxLength}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={message ? messageId : undefined}
      />
      {message && (
        <div className={messageClass} id={messageId}>
          {message}
        </div>
      )}
    </div>
  )
}
