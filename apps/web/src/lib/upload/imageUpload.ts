import { completeUpload } from "#/lib/api/uploads";

type ImageUploadTarget = {
	fileObjectId: string;
	uploadUrl: string;
};

export async function uploadImage(upload: ImageUploadTarget, file: File) {
	const response = await fetch(upload.uploadUrl, {
		method: "PUT",
		headers: { "Content-Type": file.type || "application/octet-stream" },
		body: file,
	});

	if (!response.ok) {
		throw new Error(`Upload of ${file.name} failed: ${response.status}`);
	}

	await completeUpload({ fileObjectId: upload.fileObjectId });
}
