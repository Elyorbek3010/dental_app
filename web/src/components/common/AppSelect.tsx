import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown } from 'lucide-react';

export interface AppSelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export type AppSelectSize = 'xs' | 'sm' | 'md';
export type AppSelectSurface = 'muted' | 'solid';

export interface AppSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: AppSelectOption[];
  placeholder?: string;
  disabled?: boolean;
  required?: boolean;
  id?: string;
  name?: string;
  'aria-label'?: string;
  'aria-labelledby'?: string;
  size?: AppSelectSize;
  surface?: AppSelectSurface;
  leftIcon?: React.ReactNode;
  className?: string;
  menuClassName?: string;
}

interface MenuCoords {
  top: number;
  left: number;
  width: number;
  maxHeight: number;
  openUpward: boolean;
}

const SIZE_CLASSES: Record<AppSelectSize, string> = {
  xs: 'px-3 py-1.5 text-xs rounded-xl gap-2',
  sm: 'px-3 py-2 text-xs rounded-xl gap-2',
  md: 'px-3 py-2.5 text-sm rounded-xl gap-2',
};

const SURFACE_CLASSES: Record<AppSelectSurface, string> = {
  muted:
    'border-[#DCE9EE] bg-[#F5FAFB] text-[#14283F] hover:border-[#B8D4DE] focus-visible:border-[#0D9488] focus-visible:bg-white dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9] dark:hover:border-[#375B80] dark:focus-visible:border-[#2DD4BF] dark:focus-visible:bg-[#0B1728]',
  solid:
    'border-[#DCE9EE] bg-white text-[#14283F] hover:border-[#B8D4DE] focus-visible:border-[#0D9488] focus-visible:bg-white dark:border-[#253F5B] dark:bg-[#1A3047] dark:text-[#F1F5F9] dark:hover:border-[#375B80] dark:focus-visible:border-[#2DD4BF] dark:focus-visible:bg-[#12243A]',
};

export const AppSelect: React.FC<AppSelectProps> = ({
  value,
  onChange,
  options,
  placeholder,
  disabled = false,
  required = false,
  id,
  name,
  'aria-label': ariaLabel,
  'aria-labelledby': ariaLabelledBy,
  size = 'md',
  surface = 'muted',
  leftIcon,
  className = '',
  menuClassName = '',
}) => {
  const generatedId = useId();
  const triggerId = id ?? `app-select-${generatedId}`;
  const listboxId = `${triggerId}-listbox`;

  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const optionRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const typeaheadRef = useRef<{ buffer: string; timer: number | null }>({
    buffer: '',
    timer: null,
  });

  const [isOpen, setIsOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState<number>(-1);
  const [coords, setCoords] = useState<MenuCoords | null>(null);

  const selectedOption = useMemo(
    () => options.find((opt) => opt.value === value) ?? null,
    [options, value]
  );

  const firstEnabledIndex = useMemo(
    () => options.findIndex((opt) => !opt.disabled),
    [options]
  );

  const updateMenuPosition = useCallback(() => {
    const el = triggerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const viewportH = window.innerHeight;
    const viewportW = window.innerWidth;
    const spaceBelow = viewportH - rect.bottom - 12;
    const spaceAbove = rect.top - 12;
    const preferredMax = 260;
    const openUpward = spaceBelow < 180 && spaceAbove > spaceBelow;
    const maxHeight = Math.max(
      120,
      Math.min(preferredMax, openUpward ? spaceAbove : spaceBelow)
    );
    const minWidth = Math.max(rect.width, 160);
    const clampedWidth = Math.min(minWidth, viewportW - 16);
    const left = Math.max(8, Math.min(rect.left, viewportW - clampedWidth - 8));

    setCoords({
      top: openUpward ? rect.top - 6 : rect.bottom + 6,
      left,
      width: Math.max(rect.width, Math.min(clampedWidth, Math.max(rect.width, 220))),
      maxHeight,
      openUpward,
    });
  }, []);

  const openMenu = useCallback(() => {
    if (disabled) return;
    const selectedIdx = options.findIndex((opt) => opt.value === value && !opt.disabled);
    setHighlightedIndex(selectedIdx >= 0 ? selectedIdx : firstEnabledIndex);
    updateMenuPosition();
    setIsOpen(true);
  }, [disabled, firstEnabledIndex, options, updateMenuPosition, value]);

  const closeMenu = useCallback((returnFocus = false) => {
    setIsOpen(false);
    if (returnFocus) {
      requestAnimationFrame(() => triggerRef.current?.focus());
    }
  }, []);

  const selectIndex = useCallback(
    (idx: number) => {
      const opt = options[idx];
      if (!opt || opt.disabled) return;
      onChange(opt.value);
      closeMenu(true);
    },
    [closeMenu, onChange, options]
  );

  const moveHighlight = useCallback(
    (direction: 1 | -1) => {
      if (options.length === 0) return;
      let idx = highlightedIndex;
      for (let step = 0; step < options.length; step++) {
        idx =
          idx < 0
            ? direction === 1
              ? 0
              : options.length - 1
            : (idx + direction + options.length) % options.length;
        if (!options[idx].disabled) {
          setHighlightedIndex(idx);
          return;
        }
      }
    },
    [highlightedIndex, options]
  );

  useEffect(() => {
    if (!isOpen) return;

    const handleOutside = (event: MouseEvent | TouchEvent) => {
      const target = event.target as Node;
      if (
        triggerRef.current?.contains(target) ||
        menuRef.current?.contains(target)
      ) {
        return;
      }
      closeMenu(false);
    };

    const handleReposition = () => {
      updateMenuPosition();
    };

    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('touchstart', handleOutside);
    window.addEventListener('resize', handleReposition);
    window.addEventListener('scroll', handleReposition, true);

    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('touchstart', handleOutside);
      window.removeEventListener('resize', handleReposition);
      window.removeEventListener('scroll', handleReposition, true);
    };
  }, [closeMenu, isOpen, updateMenuPosition]);

  useEffect(() => {
    if (!isOpen || highlightedIndex < 0) return;
    optionRefs.current[highlightedIndex]?.scrollIntoView({ block: 'nearest' });
  }, [highlightedIndex, isOpen]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return;

    switch (e.key) {
      case 'ArrowDown': {
        e.preventDefault();
        if (!isOpen) {
          openMenu();
        } else {
          moveHighlight(1);
        }
        return;
      }
      case 'ArrowUp': {
        e.preventDefault();
        if (!isOpen) {
          openMenu();
        } else {
          moveHighlight(-1);
        }
        return;
      }
      case 'Home': {
        if (!isOpen) return;
        e.preventDefault();
        if (firstEnabledIndex >= 0) setHighlightedIndex(firstEnabledIndex);
        return;
      }
      case 'End': {
        if (!isOpen) return;
        e.preventDefault();
        for (let i = options.length - 1; i >= 0; i--) {
          if (!options[i].disabled) {
            setHighlightedIndex(i);
            break;
          }
        }
        return;
      }
      case 'Enter':
      case ' ': {
        e.preventDefault();
        if (!isOpen) {
          openMenu();
        } else if (highlightedIndex >= 0) {
          selectIndex(highlightedIndex);
        }
        return;
      }
      case 'Escape': {
        if (isOpen) {
          e.preventDefault();
          e.stopPropagation();
          closeMenu(true);
        }
        return;
      }
      case 'Tab': {
        if (isOpen) {
          closeMenu(false);
        }
        return;
      }
      default: {
        if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
          const state = typeaheadRef.current;
          if (state.timer !== null) window.clearTimeout(state.timer);
          state.buffer += e.key.toLowerCase();
          state.timer = window.setTimeout(() => {
            state.buffer = '';
            state.timer = null;
          }, 500);

          const start = isOpen && highlightedIndex >= 0 ? highlightedIndex + 1 : 0;
          for (let offset = 0; offset < options.length; offset++) {
            const idx = (start + offset) % options.length;
            const opt = options[idx];
            if (!opt.disabled && opt.label.toLowerCase().startsWith(state.buffer)) {
              if (!isOpen) {
                onChange(opt.value);
              } else {
                setHighlightedIndex(idx);
              }
              break;
            }
          }
        }
      }
    }
  };

  const displayLabel = selectedOption ? selectedOption.label : placeholder ?? '';
  const isPlaceholder = !selectedOption || selectedOption.value === '';

  return (
    <div className={`relative ${className}`}>
      {required && (
        <input
          type="text"
          tabIndex={-1}
          aria-hidden="true"
          required
          name={name}
          value={value}
          onChange={() => {}}
          onFocus={() => triggerRef.current?.focus()}
          className="pointer-events-none absolute inset-x-0 bottom-0 h-px w-full opacity-0"
        />
      )}

      <button
        ref={triggerRef}
        id={triggerId}
        type="button"
        disabled={disabled}
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-controls={listboxId}
        aria-label={ariaLabel}
        aria-labelledby={ariaLabelledBy}
        onClick={() => (isOpen ? closeMenu(false) : openMenu())}
        onKeyDown={handleKeyDown}
        className={`flex w-full items-center justify-between border font-medium transition-colors focus:outline-hidden focus-visible:ring-2 focus-visible:ring-[#0D9488]/20 dark:focus-visible:ring-[#2DD4BF]/25 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer ${SIZE_CLASSES[size]} ${SURFACE_CLASSES[surface]}`}
      >
        <span className="flex min-w-0 flex-1 items-center gap-2 text-left">
          {leftIcon && (
            <span className="shrink-0 text-[#64748B] dark:text-[#A5B4C7]">{leftIcon}</span>
          )}
          <span
            className={`truncate ${
              isPlaceholder ? 'text-[#64748B] dark:text-[#A5B4C7]' : ''
            }`}
          >
            {displayLabel}
          </span>
        </span>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-[#64748B] transition-transform duration-150 dark:text-[#A5B4C7] ${
            isOpen ? 'rotate-180' : ''
          }`}
        />
      </button>

      {isOpen &&
        coords &&
        createPortal(
          <div
            ref={menuRef}
            id={listboxId}
            role="listbox"
            aria-label={ariaLabel}
            aria-labelledby={ariaLabelledBy}
            style={{
              position: 'fixed',
              left: coords.left,
              width: coords.width,
              maxHeight: coords.maxHeight,
              ...(coords.openUpward
                ? { bottom: window.innerHeight - coords.top }
                : { top: coords.top }),
            }}
            className={`z-[120] overflow-y-auto rounded-xl border border-[#DCE9EE] bg-white p-1.5 text-[#14283F] shadow-xl dark:border-[#253F5B] dark:bg-[#12243A] dark:text-[#F1F5F9] dark:shadow-2xl ${menuClassName}`}
          >
            {options.length === 0 ? (
              <div className="px-3 py-2 text-xs text-[#64748B] dark:text-[#A5B4C7]">
                —
              </div>
            ) : (
              options.map((opt, idx) => {
                const isSelected = opt.value === value;
                const isHighlighted = idx === highlightedIndex;
                return (
                  <button
                    key={`${opt.value}-${idx}`}
                    ref={(el) => {
                      optionRefs.current[idx] = el;
                    }}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    aria-disabled={opt.disabled || undefined}
                    disabled={opt.disabled}
                    onMouseEnter={() => {
                      if (!opt.disabled) setHighlightedIndex(idx);
                    }}
                    onClick={() => selectIndex(idx)}
                    className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-xs sm:text-sm transition-colors ${
                      opt.disabled
                        ? 'cursor-not-allowed opacity-50 text-[#64748B] dark:text-[#94A3B8]'
                        : isSelected
                          ? 'cursor-pointer bg-[#DDF7F0] font-semibold text-[#0F766E] dark:bg-[#12353D] dark:text-[#2DD4BF]'
                          : isHighlighted
                            ? 'cursor-pointer bg-[#EDF6F8] font-medium text-[#14283F] dark:bg-[#1E3A5F] dark:text-[#F1F5F9]'
                            : 'cursor-pointer font-medium text-[#14283F] hover:bg-[#EDF6F8] dark:text-[#F1F5F9] dark:hover:bg-[#1E3A5F]'
                    }`}
                  >
                    <span className="truncate">{opt.label}</span>
                    {isSelected && <Check className="h-3.5 w-3.5 shrink-0" />}
                  </button>
                );
              })
            )}
          </div>,
          document.body
        )}
    </div>
  );
};
