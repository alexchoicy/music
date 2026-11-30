using System.ComponentModel.DataAnnotations;
using Music.Core.Services.Albums.Results;
using Music.Core.Services.Dropbox.Enums;
using Music.Core.Services.Files.Enums;
using Music.Core.Services.Files.Requests;

namespace Music.Core.Services.Dropbox;

public sealed class DropboxTrackMetadata
{
    public string? Title { get; init; }
    public string? Album { get; init; }
    public IReadOnlyList<string> Artists { get; init; } = [];
    public IReadOnlyList<string> AlbumArtists { get; init; } = [];
    public int? TrackNumber { get; init; }
    public int? TrackTotal { get; init; }
    public int? DiscNumber { get; init; }
    public int? DiscTotal { get; init; }
    public int? Year { get; init; }
    public string? Date { get; init; }
    public IReadOnlyList<string> Genres { get; init; } = [];
}

public sealed class CreateDropboxItemRequest : IValidatableObject
{
    public required string ClientReferenceId { get; init; }
    public required FileRequest Audio { get; init; }
    public FileRequest? Cover { get; init; }
    public required DropboxTrackMetadata Metadata { get; init; }

    public IEnumerable<ValidationResult> Validate(ValidationContext validationContext)
    {
        if (string.IsNullOrWhiteSpace(ClientReferenceId))
            yield return new ValidationResult(
                "ClientReferenceId is required.",
                [nameof(ClientReferenceId)]
            );

        if (Audio?.MimeType?.StartsWith("audio/", StringComparison.OrdinalIgnoreCase) != true)
            yield return new ValidationResult("Dropped files must be audio.", [nameof(Audio)]);

        if (
            Cover is not null
            && Cover.MimeType?.StartsWith("image/", StringComparison.OrdinalIgnoreCase) != true
        )
            yield return new ValidationResult("Cover must be an image.", [nameof(Cover)]);
    }
}

public sealed record CreateDropboxItemResult
{
    public required string ClientReferenceId { get; init; }
    public required string FileName { get; init; }
    public bool IsSuccess { get; init; }
    public string? ErrorMessage { get; init; }
    public int? DropboxItemId { get; init; }

    public CreateAlbumTrackUploadItemResult? Audio { get; init; }

    public CreateAlbumImageUploadItemResult? Cover { get; init; }
}

public sealed record DropboxItemListItem
{
    public required int DropboxItemId { get; init; }
    public required DropboxItemStatus Status { get; init; }
    public required Guid AudioFileObjectId { get; init; }
    public required string FileName { get; init; }
    public required string Blake3Hash { get; init; }
    public required FileProcessingStatus AudioProcessingStatus { get; init; }
    public required long SizeInBytes { get; init; }
    public int? DurationInMs { get; init; }
    public string? Codec { get; init; }
    public bool Lossless { get; init; }
    public int? AudioSampleRate { get; init; }
    public int? BitsPerSample { get; init; }
    public string? CoverUrl { get; init; }
    public required DropboxTrackMetadata Metadata { get; init; }
    public string? UploadedByUserName { get; init; }
    public required DateTimeOffset CreatedAt { get; init; }
}
