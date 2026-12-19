import type * as API from "@music/api";
import type { IAudioMetadata } from "music-metadata";

import { createDropboxItems } from "#/lib/api/dropbox";
import { uploadImage } from "#/lib/upload/imageUpload";
import {
	createTrackAudioRequest,
	processDroppedFiles,
} from "#/lib/utils/upload";
import type { ProcessedFileData } from "#/lib/utils/upload";
import { useUploadStore } from "#/store/uploadStore";

export type SendToDropboxResult = {
	addedCount: number;
	failed: { fileName: string; message: string }[];
	failedCoverCount: number;
};

function buildMetadata(metadata: IAudioMetadata): API.DropboxTrackMetadata {
	const { common } = metadata;

	return {
		title: common.title?.trim() || null,
		album: common.album?.trim() || null,
		artists: common.artists ?? [],
		albumArtists: common.albumArtists ?? [],
		trackNumber: common.trackNumber ?? null,
		trackTotal: common.trackTotal ?? null,
		discNumber: common.discNumber ?? null,
		discTotal: common.discTotal ?? null,
		year: common.year ?? null,
		date: common.date ?? null,
		genres: common.genres ?? [],
	};
}

function buildRequest(
	fileData: ProcessedFileData,
): API.CreateDropboxItemRequest {
	const durationInMs = Math.round(
		(fileData.metadata.format.duration ?? 0) * 1000,
	);

	return {
		clientReferenceId: fileData.blake3Hash,
		audio: createTrackAudioRequest(fileData, durationInMs).file,
		cover: fileData.cover?.imageRequest.file ?? null,
		metadata: buildMetadata(fileData.metadata),
	};
}

export async function sendToDropbox(
	files: File[],
): Promise<SendToDropboxResult> {
	const { processedFiles, failedFileNames } = await processDroppedFiles(files);
	const failed: SendToDropboxResult["failed"] = failedFileNames.map(
		(fileName) => ({
			fileName,
			message: "Could not read this file",
		}),
	);

	const fileByHash = new Map<string, ProcessedFileData>();
	for (const fileData of processedFiles) {
		if (fileByHash.has(fileData.blake3Hash)) {
			if (fileData.cover) URL.revokeObjectURL(fileData.cover.localURL);
			continue;
		}
		fileByHash.set(fileData.blake3Hash, fileData);
	}

	const coverFileByHash = new Map<string, File>();
	for (const fileData of fileByHash.values()) {
		if (!fileData.cover) continue;
		coverFileByHash.set(fileData.cover.blake3Hash, fileData.cover.file);
		URL.revokeObjectURL(fileData.cover.localURL);
	}

	const uniqueFiles = [...fileByHash.values()];
	if (uniqueFiles.length === 0)
		return { addedCount: 0, failed, failedCoverCount: 0 };

	let results: API.CreateDropboxItemResult[];
	try {
		results = await createDropboxItems(uniqueFiles.map(buildRequest));
	} catch (error) {
		const message =
			error instanceof Error ? error.message : "Could not add to the dropbox";
		failed.push(
			...uniqueFiles.map((fileData) => ({
				fileName: fileData.file.name,
				message,
			})),
		);
		return { addedCount: 0, failed, failedCoverCount: 0 };
	}

	const coverUploads = new Map<
		string,
		{ upload: API.CreateAlbumImageUploadItemResult; file: File }
	>();
	const audioUploads: API.CreateAlbumTrackUploadItemResult[] = [];
	let addedCount = 0;

	for (const result of results) {
		if (!result.isSuccess) {
			failed.push({
				fileName: result.fileName,
				message: result.errorMessage ?? "Could not add to the dropbox",
			});
			continue;
		}

		addedCount += 1;

		const cover = result.cover;
		const coverFile = cover ? coverFileByHash.get(cover.blake3Hash) : undefined;
		if (cover && coverFile)
			coverUploads.set(cover.blake3Hash, { upload: cover, file: coverFile });

		const fileData = fileByHash.get(result.clientReferenceId);
		const queuedStatus =
			useUploadStore.getState().fileByBlake3[result.clientReferenceId]?.status;
		const isAlreadyQueued =
			queuedStatus === "Queued" || queuedStatus === "Uploading";
		if (result.audio && fileData && !isAlreadyQueued) {
			useUploadStore.getState().addFile(fileData.file, fileData.blake3Hash);
			audioUploads.push(result.audio);
		}
	}

	if (audioUploads.length > 0)
		useUploadStore.getState().startUpload(audioUploads);

	const coverResults = await Promise.allSettled(
		[...coverUploads.values()].map(({ upload, file }) =>
			uploadImage(upload, file),
		),
	);
	const failedCoverCount = coverResults.filter(
		(result) => result.status === "rejected",
	).length;

	return { addedCount, failed, failedCoverCount };
}
