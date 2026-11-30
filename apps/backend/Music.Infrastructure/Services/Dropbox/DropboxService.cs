using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging;
using Music.Core.Common.Exceptions;
using Music.Core.Entities;
using Music.Core.Options;
using Music.Core.Services.Albums.Results;
using Music.Core.Services.Dropbox;
using Music.Core.Services.Dropbox.Enums;
using Music.Core.Services.Files.Enums;
using Music.Core.Services.Files.Requests;
using Music.Core.Storage;
using Music.Infrastructure.Data;

namespace Music.Infrastructure.Services.Dropbox;

public class DropboxService(
    AppDbContext dbContext,
    IContentService contentService,
    IAssetsService assetsService,
    ILogger<DropboxService> logger
) : IDropboxService
{
    private readonly AppDbContext _dbContext = dbContext;
    private readonly IContentService _contentService = contentService;
    private readonly IAssetsService _assetsService = assetsService;
    private readonly ILogger<DropboxService> _logger = logger;

    public async Task<IReadOnlyList<CreateDropboxItemResult>> CreateAsync(
        IReadOnlyList<CreateDropboxItemRequest> items,
        string userId,
        CancellationToken cancellationToken = default
    )
    {
        List<CreateDropboxItemResult> results = new(items.Count);

        foreach (CreateDropboxItemRequest item in items)
        {
            try
            {
                results.Add(await CreateSingleAsync(item, userId, cancellationToken));
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                throw;
            }
            catch (Exception ex)
            {
                _logger.LogError(
                    ex,
                    "Error creating dropbox item {FileName}",
                    item.Audio.OriginalFileName
                );
                _dbContext.ChangeTracker.Clear();
                results.Add(Failure(item, "Failed to add this file"));
            }
        }

        return results;
    }

    private async Task<CreateDropboxItemResult> CreateSingleAsync(
        CreateDropboxItemRequest item,
        string userId,
        CancellationToken cancellationToken
    )
    {
        StoredFile? existingAudio = await _dbContext
            .StoredFiles.AsSplitQuery()
            .Include(file => file.FileObjects)
            .Include(file => file.DropboxItems)
            .Include(file => file.TrackAudios)
            .FirstOrDefaultAsync(
                file => file.OriginalBlake3Hash == item.Audio.Blake3Hash,
                cancellationToken
            );

        if (existingAudio is not null)
            return await ResumeExistingAsync(item, existingAudio, userId, cancellationToken);

        string audioPath = _contentService.GetStoragePath(
            MediaFolderOptions.OriginalMusic,
            item.Audio.Blake3Hash,
            item.Audio.MimeType
        );

        (StoredFile audioFile, FileObject audioObject) = _contentService.CreateStoredFileWithObject(
            item.Audio,
            FileType.Audio,
            audioPath,
            StorageArea.Content,
            FileObjectVariant.Original,
            userId
        );

        _dbContext.StoredFiles.Add(audioFile);
        _dbContext.FileObjects.Add(audioObject);

        (StoredFile? coverFile, CreateAlbumImageUploadItemResult? coverUpload) = item.Cover is null
            ? (null, null)
            : await GetOrCreateCoverAsync(item.Cover, userId, cancellationToken);

        DropboxItem dropboxItem = new()
        {
            AudioFile = audioFile,
            CoverFile = coverFile,
            UploadedByUserId = userId,
            Metadata = item.Metadata,
        };

        _dbContext.DropboxItems.Add(dropboxItem);

        CreateAlbumTrackUploadItemResult audioUpload = await CreateAudioUploadAsync(
            audioObject,
            item.Audio,
            cancellationToken
        );
        await _dbContext.SaveChangesAsync(cancellationToken);

        return new CreateDropboxItemResult
        {
            ClientReferenceId = item.ClientReferenceId,
            FileName = item.Audio.OriginalFileName,
            IsSuccess = true,
            DropboxItemId = dropboxItem.Id,
            Audio = audioUpload,
            Cover = coverUpload,
        };
    }

    private async Task<CreateDropboxItemResult> ResumeExistingAsync(
        CreateDropboxItemRequest item,
        StoredFile existingAudio,
        string userId,
        CancellationToken cancellationToken
    )
    {
        if (existingAudio.TrackAudios.Count > 0)
            return Failure(item, "Already in the library");

        DropboxItem? dropboxItem = existingAudio.DropboxItems.FirstOrDefault();
        if (dropboxItem is null)
            return Failure(item, "This file already exists");

        if (dropboxItem.Status == DropboxItemStatus.Resolved)
            return Failure(item, "Already in the library");

        FileObject? original = existingAudio.FileObjects.FirstOrDefault(fileObject =>
            fileObject.FileObjectVariant == FileObjectVariant.Original
        );
        if (original is null)
            return Failure(item, "This file already exists");

        bool isAudioPending = original.ProcessingStatus == FileProcessingStatus.Pending;
        if (isAudioPending && existingAudio.UploadedByUserId != userId)
            return Failure(item, "Another user is uploading this file");

        CreateAlbumImageUploadItemResult? coverUpload = null;
        if (item.Cover is not null)
        {
            (StoredFile? coverFile, coverUpload) = await GetOrCreateCoverAsync(
                item.Cover,
                userId,
                cancellationToken
            );
            dropboxItem.CoverFile ??= coverFile;
        }

        CreateAlbumTrackUploadItemResult? audioUpload = isAudioPending
            ? await CreateAudioUploadAsync(original, item.Audio, cancellationToken)
            : null;
        await _dbContext.SaveChangesAsync(cancellationToken);

        return new CreateDropboxItemResult
        {
            ClientReferenceId = item.ClientReferenceId,
            FileName = item.Audio.OriginalFileName,
            IsSuccess = true,
            DropboxItemId = dropboxItem.Id,
            Audio = audioUpload,
            Cover = coverUpload,
        };
    }

    private async Task<(
        StoredFile? File,
        CreateAlbumImageUploadItemResult? Upload
    )> GetOrCreateCoverAsync(FileRequest cover, string userId, CancellationToken cancellationToken)
    {
        StoredFile? storedFile = await _dbContext
            .StoredFiles.Include(file => file.FileObjects)
            .FirstOrDefaultAsync(
                file => file.OriginalBlake3Hash == cover.Blake3Hash,
                cancellationToken
            );

        FileObject? uploadTarget = null;

        if (storedFile is null)
        {
            string coverPath = _assetsService.GetStoragePath(
                MediaFolderOptions.AssetsCover,
                cover.Blake3Hash,
                cover.MimeType
            );

            (storedFile, uploadTarget) = _assetsService.CreateStoredFileWithObject(
                cover,
                FileType.Image,
                coverPath,
                StorageArea.Assets,
                FileObjectVariant.Original,
                userId
            );

            _dbContext.StoredFiles.Add(storedFile);
            _dbContext.FileObjects.Add(uploadTarget);
        }
        else if (storedFile.Type != FileType.Image)
        {
            return (null, null);
        }
        else if (storedFile.UploadedByUserId == userId)
        {
            uploadTarget = storedFile.FileObjects.FirstOrDefault(fileObject =>
                fileObject
                    is {
                        FileObjectVariant: FileObjectVariant.Original,
                        ProcessingStatus: FileProcessingStatus.Pending,
                    }
            );
        }

        if (uploadTarget is null)
            return (storedFile, null);

        return (
            storedFile,
            new CreateAlbumImageUploadItemResult
            {
                ClientReferenceId = cover.Blake3Hash,
                FileObjectId = uploadTarget.Id,
                Blake3Hash = cover.Blake3Hash,
                FileName = cover.OriginalFileName,
                UploadUrl = _assetsService.CreateUploadUrlAsync(
                    uploadTarget.StoragePath,
                    uploadTarget.MimeType,
                    cancellationToken
                ),
            }
        );
    }

    private async Task<CreateAlbumTrackUploadItemResult> CreateAudioUploadAsync(
        FileObject audioObject,
        FileRequest audio,
        CancellationToken cancellationToken
    ) =>
        new()
        {
            FileObjectId = audioObject.Id,
            Blake3Hash = audio.Blake3Hash,
            FileName = audio.OriginalFileName,
            MultipartUploadInfo = await _contentService.CreateMultipartUploadAsync(
                audioObject.StoragePath,
                audioObject.MimeType,
                audioObject.SizeInBytes,
                cancellationToken
            ),
        };

    private static CreateDropboxItemResult Failure(
        CreateDropboxItemRequest item,
        string errorMessage
    ) =>
        new()
        {
            ClientReferenceId = item.ClientReferenceId,
            FileName = item.Audio.OriginalFileName,
            IsSuccess = false,
            ErrorMessage = errorMessage,
        };

    public async Task<IReadOnlyList<DropboxItemListItem>> GetListAsync(
        DropboxItemStatus? status,
        CancellationToken cancellationToken = default
    )
    {
        IQueryable<DropboxItem> query = _dbContext.DropboxItems.AsNoTracking();

        if (status is not null)
            query = query.Where(item => item.Status == status);

        var rows = await query
            .OrderByDescending(item => item.CreatedAt)
            .Select(item => new
            {
                Item = item,
                AudioFile = item.AudioFile!,
                AudioObject = item.AudioFile!.FileObjects.FirstOrDefault(fileObject =>
                    fileObject.FileObjectVariant == FileObjectVariant.Original
                ),
                CoverObject = item.CoverFile == null
                    ? null
                    : item.CoverFile.FileObjects.FirstOrDefault(fileObject =>
                        fileObject.FileObjectVariant == FileObjectVariant.Original
                    ),
                UploadedByUserName = _dbContext
                    .Users.Where(user => user.Id == item.UploadedByUserId)
                    .Select(user => user.UserName)
                    .FirstOrDefault(),
            })
            .ToListAsync(cancellationToken);

        return rows.Where(row => row.AudioObject is not null)
            .Select(row => new DropboxItemListItem
            {
                DropboxItemId = row.Item.Id,
                Status = row.Item.Status,
                AudioFileObjectId = row.AudioObject!.Id,
                FileName = row.AudioFile.OriginalFileName,
                Blake3Hash = row.AudioFile.OriginalBlake3Hash,
                AudioProcessingStatus = row.AudioObject.ProcessingStatus,
                SizeInBytes = row.AudioObject.SizeInBytes,
                DurationInMs = row.AudioObject.DurationInMs,
                Codec = row.AudioObject.Codec,
                Lossless = row.AudioObject.Lossless,
                AudioSampleRate = row.AudioObject.AudioSampleRate,
                BitsPerSample = row.AudioObject.BitsPerSample,
                CoverUrl = row.CoverObject is { ProcessingStatus: not FileProcessingStatus.Pending }
                    ? _assetsService.GetUrl(row.CoverObject.StoragePath)
                    : null,
                Metadata = row.Item.Metadata,
                UploadedByUserName = row.UploadedByUserName,
                CreatedAt = row.Item.CreatedAt,
            })
            .ToList();
    }
}
