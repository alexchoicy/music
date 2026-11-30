using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Identity.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.ChangeTracking;
using Music.Core.Common.Utils;
using Music.Core.Entities;
using Music.Core.Workers;
using Music.Infrastructure.Entities;

namespace Music.Infrastructure.Data;

public class AppDbContext(DbContextOptions<AppDbContext> options)
    : IdentityDbContext<User>(options),
        IWorkerJobStore
{
    public DbSet<AuthToken> AuthTokens { get; set; }

    public DbSet<Language> Languages { get; set; }

    public DbSet<Party> Parties { get; set; }
    public DbSet<PartyExternalInfo> PartyExternalInfos { get; set; }
    public DbSet<PartyAlias> PartyAliases { get; set; }
    public DbSet<PartyMembership> PartyMemberships { get; set; }
    public DbSet<PartyImage> PartyImages { get; set; }
    public DbSet<Album> Albums { get; set; }
    public DbSet<AlbumDisc> AlbumDiscs { get; set; }
    public DbSet<AlbumCredit> AlbumCredits { get; set; }
    public DbSet<AlbumImage> AlbumImages { get; set; }
    public DbSet<Track> Tracks { get; set; }
    public DbSet<AlbumTrack> AlbumTracks { get; set; }
    public DbSet<TrackAudio> TrackAudios { get; set; }
    public DbSet<TrackCredit> TrackCredits { get; set; }
    public DbSet<Subtitle> Subtitles { get; set; }
    public DbSet<StoredFile> StoredFiles { get; set; }
    public DbSet<FileObject> FileObjects { get; set; }
    public DbSet<Concert> Concerts { get; set; }
    public DbSet<ConcertImage> ConcertImages { get; set; }
    public DbSet<ConcertAlbum> ConcertAlbums { get; set; }
    public DbSet<ConcertParty> ConcertParties { get; set; }
    public DbSet<ConcertFile> ConcertFiles { get; set; }

    public DbSet<Extra> Extras { get; set; }
    public DbSet<ExtraAsset> ExtraAssets { get; set; }
    public DbSet<ExtraAlbum> ExtraAlbums { get; set; }
    public DbSet<ExtraConcert> ExtraConcerts { get; set; }
    public DbSet<ExtraParty> ExtraParties { get; set; }

    public DbSet<Playlist> Playlists { get; set; }
    public DbSet<PlaylistEntry> PlaylistEntries { get; set; }

    public DbSet<ListeningHistoryEntry> ListeningHistoryEntries { get; set; }
    public DbSet<PlaybackResumePoint> PlaybackResumePoints { get; set; }

    public DbSet<DropboxItem> DropboxItems { get; set; }

    public DbSet<WorkerJob> WorkerJobs { get; set; }

    public void AddWorkerJob(WorkerJob job) => WorkerJobs.Add(job);

    [DbFunction("immutable_unaccent", "public")]
    public static string ImmutableUnaccent(string value) =>
        throw new NotSupportedException("Only for use in EF queries.");

    protected override void OnModelCreating(ModelBuilder builder)
    {
        base.OnModelCreating(builder);
        builder.ApplyConfigurationsFromAssembly(typeof(AppDbContext).Assembly);

        List<IdentityRole> roles =
        [
            new IdentityRole
            {
                Id = "00000000-0000-0000-0000-000000000001",
                Name = Music.Core.Services.Auth.Enums.Roles.Admin.ToString(),
                NormalizedName = Music.Core.Services.Auth.Enums.Roles.Admin.ToString().ToUpper(),
                ConcurrencyStamp = "508a0eaf-dbca-47d9-baeb-597b81a4957e",
            },
            new IdentityRole
            {
                Id = "00000000-0000-0000-0000-000000000002",
                Name = Music.Core.Services.Auth.Enums.Roles.Uploader.ToString(),
                NormalizedName = Music.Core.Services.Auth.Enums.Roles.Uploader.ToString().ToUpper(),
                ConcurrencyStamp = "70b645e2-64b9-4d69-8a37-46413af238b0",
            },
            new IdentityRole
            {
                Id = "00000000-0000-0000-0000-000000000003",
                Name = Music.Core.Services.Auth.Enums.Roles.User.ToString(),
                NormalizedName = Music.Core.Services.Auth.Enums.Roles.User.ToString().ToUpper(),
                ConcurrencyStamp = "70b645e2-64b9-4d69-8a37-46413af238b0",
            },
            new IdentityRole
            {
                Id = "00000000-0000-0000-0000-000000000004",
                Name = Music.Core.Services.Auth.Enums.Roles.Owner.ToString(),
                NormalizedName = Music.Core.Services.Auth.Enums.Roles.Owner.ToString().ToUpper(),
                ConcurrencyStamp = "70b645e2-64b9-4d69-8a37-46413af238b0",
            },
        ];

        builder.Entity<IdentityRole>().HasData(roles);
    }

    public override int SaveChanges()
    {
        NormalizeEntities();
        return base.SaveChanges();
    }

    public override Task<int> SaveChangesAsync(CancellationToken cancellationToken = default)
    {
        NormalizeEntities();
        return base.SaveChangesAsync(cancellationToken);
    }

    private static void UpdateTimestamps(EntityEntry entry, DateTimeOffset now)
    {
        if (
            entry.Metadata.FindProperty("CreatedAt") is not null
            && entry.State == EntityState.Added
        )
        {
            var createdAt = entry.Property("CreatedAt").CurrentValue;
            if (createdAt is null || createdAt.Equals(default(DateTimeOffset)))
            {
                entry.Property("CreatedAt").CurrentValue = now;
            }
        }

        if (entry.Metadata.FindProperty("UpdatedAt") is not null)
        {
            entry.Property("UpdatedAt").CurrentValue = now;
        }
    }

    private void NormalizeEntities()
    {
        DateTimeOffset now = DateTimeOffset.UtcNow;

        IEnumerable<EntityEntry> entries = ChangeTracker
            .Entries()
            .Where(entry => entry.State is EntityState.Added or EntityState.Modified);

        foreach (var entry in entries)
        {
            UpdateTimestamps(entry, now);

            switch (entry.Entity)
            {
                case Party party:
                    party.NormalizedName = StringUtils.NormalizeString(party.Name);
                    break;
                case PartyAlias partyAlias:
                    partyAlias.NormalizedName = StringUtils.NormalizeString(partyAlias.Name);
                    break;
                case Album album:
                    album.NormalizedTitle = StringUtils.NormalizeString(album.Title);
                    break;
                case Concert concert:
                    concert.NormalizedTitle = StringUtils.NormalizeString(concert.Title);
                    break;
                case Track track:
                    track.NormalizedTitle = StringUtils.NormalizeString(track.Title);
                    break;
            }
        }
    }
}
