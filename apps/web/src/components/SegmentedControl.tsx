import { useRef, type KeyboardEvent } from "react";

import "./ui.css";

export interface SegmentedOption<T extends string = string> {
  value: T;
  label: string;
  disabled?: boolean;
}

export interface SegmentedControlProps<T extends string = string> {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  /** Nhãn trình đọc màn hình cho nhóm nút chọn. */
  label: string;
  disabled?: boolean;
  size?: "default" | "small";
  className?: string;
}

/**
 * Nhóm nút chọn một giá trị chuẩn WAI-ARIA (`radiogroup` / `radio`).
 * Hỗ trợ di chuyển và chọn bằng phím ← / → / ↑ / ↓ / Home / End.
 */
export function SegmentedControl<T extends string = string>({
  options,
  value,
  onChange,
  label,
  disabled = false,
  size = "default",
  className = "",
}: SegmentedControlProps<T>) {
  const optionRefs = useRef<Map<T, HTMLButtonElement | null>>(new Map());
  const enabledOptions = disabled ? [] : options.filter((option) => !option.disabled);
  const focusableValue = enabledOptions.some((option) => option.value === value)
    ? value
    : enabledOptions[0]?.value;

  function moveTo(target: SegmentedOption<T> | undefined) {
    if (!target || disabled || target.disabled) return;
    optionRefs.current.get(target.value)?.focus();
    if (target.value !== value) onChange(target.value);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentValue: T) {
    if (enabledOptions.length === 0) return;
    const index = enabledOptions.findIndex((option) => option.value === currentValue);
    if (index < 0) return;

    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault();
      moveTo(enabledOptions[(index + 1) % enabledOptions.length]);
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault();
      moveTo(enabledOptions[(index - 1 + enabledOptions.length) % enabledOptions.length]);
    } else if (event.key === "Home") {
      event.preventDefault();
      moveTo(enabledOptions[0]);
    } else if (event.key === "End") {
      event.preventDefault();
      moveTo(enabledOptions[enabledOptions.length - 1]);
    }
  }

  return (
    <div
      className={`ui-segmented${size === "small" ? " ui-segmented--small" : ""}${className ? ` ${className}` : ""}`}
      role="radiogroup"
      aria-label={label}
    >
      {options.map((option) => {
        const checked = option.value === value;
        const isDisabled = disabled || Boolean(option.disabled);
        return (
          <button
            key={option.value}
            ref={(el) => {
              optionRefs.current.set(option.value, el);
            }}
            type="button"
            role="radio"
            className="ui-segmented__option"
            aria-checked={checked}
            tabIndex={!isDisabled && option.value === focusableValue ? 0 : -1}
            disabled={isDisabled}
            onClick={() => {
              if (!isDisabled && option.value !== value) onChange(option.value);
            }}
            onKeyDown={(event) => handleKeyDown(event, option.value)}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
