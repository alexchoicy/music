using Music.Core.Services.Dropbox.Enums;

namespace Music.Core.Services.Dropbox;

public interface IDropboxService
{
    Task<IReadOnlyList<CreateDropboxItemResult>> CreateAsync(
        IReadOnlyList<CreateDropboxItemRequest> items,
        string userId,
        CancellationToken cancellationToken = default
    );

    Task<IReadOnlyList<DropboxItemListItem>> GetListAsync(
        DropboxItemStatus? status,
        CancellationToken cancellationToken = default
    );
}
