"use client";

import type { SelectHTMLAttributes } from "react";

interface Option {
  value: string;
  label: string;
}

interface SelectProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "children"> {
  label: string;
  options: Option[];
  id: string;
}

export function Select({ label, options, id, ...props }: SelectProps) {
  return (
    <div className="vs-field">
      <label htmlFor={id}>{label}</label>
      <select id={id} className="vs-select" {...props}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
