import type * as API from "@music/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import {
	CheckIcon,
	Disc3Icon,
	InboxIcon,
	InfoIcon,
	RefreshCwIcon,
	UploadIcon,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { PageHeader } from "#/components/app/PageHeader";
import { Badge } from "#/components/base/badge";
import { Button } from "#/components/base/button";
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from "#/components/base/table";
import { toastManager } from "#/components/base/toast";
import {
	Tooltip,
	TooltipPopup,
	TooltipTrigger,
} from "#/components/base/tooltip";
import { LibraryEmptyState } from "#/components/library/LibraryStates";
import { PlaylistArtwork } from "#/components/playlist/PlaylistArtwork";
import { UploadDropZone } from "#/components/upload/UploadDropZone";
import { dropboxQueries } from "#/lib/queries/dropbox.queries";
import { sendToDropbox } from "#/lib/upload/dropboxUpload";
import { formatRelativeTime } from "#/lib/utils/date";
import { formatFileSize } from "#/lib/utils/file";
import { formatDurationInHoursMinutesSeconds } from "#/lib/utils/music";
import { useUploadStore } from "#/store/uploadStore";
import type { UploadJobStatus } from "#/store/uploadStore";

export const Route = createFileRoute("/_authed/dropbox/")({
	component: RouteComponent,
	loader: ({ context }) => {
		context.queryClient.query(dropboxQueries.getItems()).catch(() => {});
	},
});

type DropboxRow = API.DropboxItemListItem & {
	uploadStatus?: UploadJobStatus;
	uploadProgress?: number;
};

function RouteComponent() {
	const queryClient = useQueryClient();
	const [sendingCount, setSendingCount] = useState(0);

	const {
		data: items = [],
		isError,
		isFetching,
		refetch,
	} = useQuery(dropboxQueries.getItems());

	const fileByBlake3 = useUploadStore((state) => state.fileByBlake3);

	const rows = useMemo(
		(): DropboxRow[] =>
			items.map((item) => {
				const upload = Object.hasOwn(fileByBlake3, item.blake3Hash)
					? fileByBlake3[item.blake3Hash]
					: undefined;
				return {
					...item,
					uploadStatus: upload?.status,
					uploadProgress:
						upload && upload.totalPartCount > 0
							? upload.uploadedPartCount / upload.totalPartCount
							: undefined,
				};
			}),
		[items, fileByBlake3],
	);

	const completedCount = rows.filter(
		(row) =>
			row.uploadStatus === "Completed" &&
			row.audioProcessingStatus === "Pending",
	).length;
	useEffect(() => {
		if (completedCount === 0) return;
		void queryClient.invalidateQueries({ queryKey: dropboxQueries.all() });
	}, [completedCount, queryClient]);

	const onDrop = async (acceptedFiles: File[]) => {
		if (acceptedFiles.length === 0) return;
		setSendingCount(acceptedFiles.length);

		try {
			const { addedCount, failed, failedCoverCount } =
				await sendToDropbox(acceptedFiles);

			if (addedCount > 0) {
				toastManager.add({
					type: "success",
					title: `${addedCount} ${addedCount === 1 ? "file" : "files"} added`,
					description:
						"Uploads keep running while you use the rest of the app.",
				});
			}

			if (failedCoverCount > 0) {
				toastManager.add({
					type: "error",
					title: `${failedCoverCount} ${failedCoverCount === 1 ? "cover" : "covers"} not uploaded`,
					description: "Drop the files again to retry the covers.",
				});
			}

			if (failed.length > 0) {
				toastManager.add({
					type: "error",
					title: `${failed.length} ${failed.length === 1 ? "file was" : "files were"} not added`,
					description: failed
						.slice(0, 3)
						.map((item) => `${item.fileName}: ${item.message}`)
						.join("\n"),
				});
			}
		} catch (error) {
			toastManager.add({
				type: "error",
				title: "Could not add files",
				description: error instanceof Error ? error.message : undefined,
			});
		} finally {
			setSendingCount(0);
			await queryClient.invalidateQueries({ queryKey: dropboxQueries.all() });
		}
	};

	return (
		<main className="flex min-h-full w-full min-w-0 flex-col gap-6 p-4 sm:p-6">
			<PageHeader eyebrow="Uploads" title="Dropbox" />

			<UploadDropZone
				accept={{ "audio/*": [] }}
				description={
					sendingCount > 0
						? `Reading tags for ${sendingCount} ${sendingCount === 1 ? "file" : "files"}…`
						: "Add audio now and set up the album later."
				}
				isProcessing={sendingCount > 0}
				onDrop={onDrop}
				rejectDescription="Only audio files can go in the dropbox."
				title="Drop music here"
			/>

			<section aria-labelledby="dropbox-items" className="flex flex-col gap-3">
				<div className="flex items-center gap-2">
					<h2
						className="text-xl font-semibold tracking-tight"
						id="dropbox-items"
					>
						Waiting for setup
					</h2>
					<span className="text-xs text-muted-foreground tabular-nums">
						{rows.length} total
					</span>
					<span className="grow" />
					<Button
						disabled={isFetching}
						loading={isFetching}
						onClick={() => void refetch()}
						size="sm"
						variant="outline"
					>
						<RefreshCwIcon aria-hidden="true" />
						Refresh
					</Button>
				</div>

				{isError && rows.length === 0 ? (
					<LibraryEmptyState
						description="Try again in a moment."
						icon={<InboxIcon aria-hidden="true" />}
						title="Unable to load the dropbox"
					/>
				) : rows.length === 0 ? (
					<LibraryEmptyState
						description="Dropped audio waits here until its album is set up."
						icon={<InboxIcon aria-hidden="true" />}
						title="The dropbox is empty"
					/>
				) : (
					<Table className="table-fixed" variant="plain">
						<TableHeader>
							<TableRow>
								<TableHead>Track</TableHead>
								<TableHead className="hidden lg:table-cell">Album</TableHead>
								<TableHead className="hidden w-48 xl:table-cell">
									File
								</TableHead>
								<TableHead className="w-32">Status</TableHead>
							</TableRow>
						</TableHeader>
						<TableBody>
							{rows.map((row) => (
								<DropboxTableRow key={row.dropboxItemId} row={row} />
							))}
						</TableBody>
					</Table>
				)}
			</section>
		</main>
	);
}

function DropboxTableRow({ row }: { row: DropboxRow }) {
	const { metadata } = row;
	const title = metadata.title ?? row.fileName;
	const artists = (metadata.artists ?? []).join(", ");
	const albumArtists = (metadata.albumArtists ?? []).join(", ");
	const position = [
		metadata.discNumber ? `Disc ${metadata.discNumber}` : null,
		metadata.trackNumber ? `Track ${metadata.trackNumber}` : null,
	]
		.filter(Boolean)
		.join(" · ");
	const fileDetails = [
		row.codec?.toUpperCase(),
		row.bitsPerSample && row.audioSampleRate
			? `${row.bitsPerSample}-bit ${Number(row.audioSampleRate) / 1000} kHz`
			: null,
		formatDurationInHoursMinutesSeconds(row.durationInMs),
		formatFileSize(row.sizeInBytes),
	]
		.filter(Boolean)
		.join(" · ");
	const addedBy = [row.uploadedByUserName, formatRelativeTime(row.createdAt)]
		.filter(Boolean)
		.join(" · ");

	return (
		<TableRow>
			<TableCell className="min-w-0">
				<div className="flex min-w-0 items-center gap-3">
					<PlaylistArtwork
						className="size-10 shrink-0 rounded-lg"
						coverUrls={[row.coverUrl ?? null]}
						fallbackIcon={<Disc3Icon className="size-4" />}
					/>
					<div className="flex min-w-0 flex-col">
						<Tooltip>
							<TooltipTrigger
								render={
									<span className="block truncate text-sm font-semibold" />
								}
							>
								{title}
							</TooltipTrigger>
							<TooltipPopup className="max-w-72 break-all">
								{row.fileName}
							</TooltipPopup>
						</Tooltip>
						<span className="truncate text-xs text-muted-foreground">
							{artists || "Unknown artist"}
						</span>
						<span className="truncate text-xs text-muted-foreground lg:hidden">
							{metadata.album ?? addedBy}
						</span>
					</div>
				</div>
			</TableCell>
			<TableCell className="hidden min-w-0 lg:table-cell">
				<div className="flex min-w-0 flex-col">
					<span className="truncate">{metadata.album ?? "—"}</span>
					<span className="truncate text-xs text-muted-foreground">
						{[albumArtists, position].filter(Boolean).join(" · ") || addedBy}
					</span>
				</div>
			</TableCell>
			<TableCell className="hidden min-w-0 xl:table-cell">
				<div className="flex min-w-0 flex-col">
					<span className="truncate text-xs">{fileDetails}</span>
					<span className="truncate text-xs text-muted-foreground">
						{addedBy}
					</span>
				</div>
			</TableCell>
			<TableCell>
				<DropboxStatusBadge row={row} />
			</TableCell>
		</TableRow>
	);
}

function DropboxStatusBadge({ row }: { row: DropboxRow }) {
	if (row.uploadStatus === "Uploading") {
		const percent =
			row.uploadProgress === undefined
				? null
				: Math.round(row.uploadProgress * 100);
		return (
			<Badge size="tag" variant="secondary">
				<UploadIcon aria-hidden="true" />
				{percent === null ? "Uploading" : `${percent}%`}
			</Badge>
		);
	}

	if (row.uploadStatus === "Queued" || row.uploadStatus === "Waiting") {
		return (
			<Badge size="tag" variant="outline">
				Queued
			</Badge>
		);
	}

	if (row.uploadStatus === "Failed") {
		return (
			<Badge size="tag" variant="error">
				<InfoIcon aria-hidden="true" />
				Failed
			</Badge>
		);
	}

	if (
		row.uploadStatus === "Completed" ||
		row.audioProcessingStatus !== "Pending"
	) {
		return (
			<Badge size="tag" variant="outline">
				<CheckIcon aria-hidden="true" />
				Uploaded
			</Badge>
		);
	}

	return (
		<Tooltip>
			<TooltipTrigger render={<span />}>
				<Badge size="tag" variant="outline">
					<InfoIcon aria-hidden="true" />
					Not uploaded
				</Badge>
			</TooltipTrigger>
			<TooltipPopup className="max-w-60">
				Drop the same file again to finish uploading it.
			</TooltipPopup>
		</Tooltip>
	);
}
