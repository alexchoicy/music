import { SearchIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { Button } from "#/components/base/button";
import {
	InputGroup,
	InputGroupAddon,
	InputGroupInput,
} from "#/components/base/input-group";

const SEARCH_DEBOUNCE_MS = 250;

export function SearchField({
	label,
	onValueChange,
	value,
}: {
	label: string;
	onValueChange: (value: string) => void;
	value: string;
}) {
	const [draft, setDraft] = useState(value);
	const [syncedValue, setSyncedValue] = useState(value);
	const debounceRef = useRef<number>(undefined);

	if (value !== syncedValue) {
		setSyncedValue(value);
		setDraft(value);
	}

	useEffect(() => () => window.clearTimeout(debounceRef.current), []);

	function debouncedChange(next: string) {
		window.clearTimeout(debounceRef.current);
		debounceRef.current = window.setTimeout(() => {
			setSyncedValue(next);
			onValueChange(next);
		}, SEARCH_DEBOUNCE_MS);
	}

	return (
		<InputGroup className="w-full sm:w-64">
			<InputGroupAddon>
				<SearchIcon aria-hidden="true" />
			</InputGroupAddon>
			<InputGroupInput
				aria-label={label}
				onChange={(event) => {
					setDraft(event.target.value);
					if (!(event.nativeEvent as InputEvent).isComposing) {
						debouncedChange(event.target.value);
					}
				}}
				onCompositionEnd={(event) => debouncedChange(event.currentTarget.value)}
				placeholder={label}
				type="search"
				value={draft}
			/>
		</InputGroup>
	);
}

export function ResetFiltersButton({
	disabled,
	onClick,
	size = "sm",
}: {
	disabled: boolean;
	onClick: () => void;
	size?: "sm" | "default";
}) {
	return (
		<Button disabled={disabled} onClick={onClick} size={size} variant="ghost">
			Reset filters
		</Button>
	);
}

export function LibraryFooter({ children }: { children: ReactNode }) {
	return (
		<footer className="mt-2 flex flex-col items-center gap-4">
			{children}
		</footer>
	);
}
