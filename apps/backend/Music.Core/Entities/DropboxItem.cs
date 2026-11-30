using Music.Core.Services.Dropbox;
using Music.Core.Services.Dropbox.Enums;

namespace Music.Core.Entities;

public class DropboxItem
{
    public int Id { get; set; }

    public DropboxItemStatus Status { get; set; } = DropboxItemStatus.Pending;

    public int AudioFileId { get; set; }
    public StoredFile? AudioFile { get; set; }

    public int? CoverFileId { get; set; }
    public StoredFile? CoverFile { get; set; }

    public DropboxTrackMetadata Metadata { get; set; } = new();

    public string? UploadedByUserId { get; set; }

    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;
    public DateTimeOffset UpdatedAt { get; set; } = DateTimeOffset.UtcNow;
}
