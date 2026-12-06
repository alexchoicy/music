using Music.Core.Common.Enums;
using Music.Core.Services.Albums;
using Music.Core.Services.Albums.Enums;
using Music.Core.Services.Albums.Requests;
using Music.Core.Services.Albums.Results;
using Music.Core.Services.Files;
using Music.Core.Services.Files.Enums;
using Music.Core.Services.Files.Requests;
using Music.Core.Services.Parties;
using Music.Core.Services.Parties.Enums;
using Music.Core.Services.Parties.Requests;

namespace Music.Core.Services.Parties;

public sealed class PartyListRequest
{
    public string? Search { get; init; }
    public CountryCode? Country { get; init; }
    public PartyType? Type { get; init; }
    public PartyKind? Kind { get; init; }
    public PartyGender? Gender { get; init; }
    public bool ExcludeNoAlbums { get; init; } = false;
    public bool ExcludeNoImage { get; init; } = false;
    public ListSortOption Sort { get; init; } = ListSortOption.TitleAsc;
    public int Limit { get; init; } = 0;
}

public sealed class PartyAlias
{
    public int Id { get; init; }
    public required string Name { get; init; } = string.Empty;
    public required string NormalizedName { get; init; } = string.Empty;
}

public sealed class PartyItems
{
    public required int PartyId { get; init; }
    public required string Name { get; init; } = string.Empty;
    public required string NormalizedName { get; init; } = string.Empty;
    public required string CoverUrl { get; init; } = string.Empty;
    public required CountryCode Country { get; init; }
    public PartyType Type { get; init; } = PartyType.Individual;
    public required PartyKind Kind { get; init; }
    public PartyGender Gender { get; init; } = PartyGender.Unknown;
    public double Similarity { get; init; }
    public required int AlbumCount { get; init; }
    public required DateTimeOffset CreatedAt { get; init; }
    public required IReadOnlyList<PartyAlias> Aliases { get; init; } = [];
}

public sealed class PartySummary
{
    public required int PartyId { get; init; }
    public required string Name { get; init; } = string.Empty;
    public ImageFileVariants? AvatarImages { get; init; }
    public PartyType Type { get; init; } = PartyType.Individual;
    public required PartyKind Kind { get; init; }
    public PartyGender Gender { get; init; } = PartyGender.Unknown;
}

public sealed class PartyDetails
{
    public string? MusicBrainzId { get; init; }
    public DateTimeOffset? DebutDate { get; init; }
    public IReadOnlyList<PartyImageDetails> Images { get; init; } = [];
    public IReadOnlyList<UpdatePartyExternalInfoRequest> ExternalInfos { get; init; } = [];
    public required int PartyId { get; init; }
    public required string Name { get; init; } = string.Empty;
    public ImageFileVariants? AvatarImages { get; init; }
    public required CountryCode Country { get; init; }
    public required string Description { get; init; } = string.Empty;
    public PartyType Type { get; init; } = PartyType.Individual;
    public required PartyKind Kind { get; init; }
    public PartyGender Gender { get; init; } = PartyGender.Unknown;
    public required IReadOnlyList<PartyAlias> Aliases { get; init; } = [];
    public required IReadOnlyList<PartyExternalInfoLink> ExternalInfoLinks { get; init; } = [];
    public required IReadOnlyList<AlbumListItem> Albums { get; init; } = [];
    public required IReadOnlyList<AlbumListItem> AppearsOnAlbums { get; init; } = [];
}

public sealed class PartyExternalInfoLink
{
    public required PartyExternalInfoType Type { get; init; }
    public required string Url { get; init; } = string.Empty;
}

public sealed class PartyImageDetails
{
    public required int Id { get; init; }
    public required Music.Core.Services.Images.Enums.ImageRole ImageRole { get; init; }
    public bool IsPrimary { get; init; }
    public FileCroppedAreaRequest? CroppedArea { get; init; }
    public string? Url { get; init; }
}
