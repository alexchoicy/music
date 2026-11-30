using Amazon.S3;
using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;
using Music.Core.Media;
using Music.Core.Media.FFmpeg;
using Music.Core.Options;
using Music.Core.Services.Albums;
using Music.Core.Services.Albums.Enums;
using Music.Core.Services.Albums.Requests;
using Music.Core.Services.Albums.Results;
using Music.Core.Services.Auth;
using Music.Core.Services.Auth.Enums;
using Music.Core.Services.Concerts;
using Music.Core.Services.Dropbox;
using Music.Core.Services.Extras;
using Music.Core.Services.Files;
using Music.Core.Services.Home;
using Music.Core.Services.Languages;
using Music.Core.Services.ListeningHistory;
using Music.Core.Services.Parties;
using Music.Core.Services.Playlists;
using Music.Core.Services.Search;
using Music.Core.Services.Stats;
using Music.Core.Services.Subtitles;
using Music.Core.Services.Tracks;
using Music.Core.Services.Uploads;
using Music.Core.Services.Uploads.Requests;
using Music.Core.Services.Uploads.Results;
using Music.Core.Services.YouTube;
using Music.Core.Storage;
using Music.Core.Workers;
using Music.Infrastructure.Data;
using Music.Infrastructure.Discord;
using Music.Infrastructure.Entities;
using Music.Infrastructure.Services.Album;
using Music.Infrastructure.Services.Auth;
using Music.Infrastructure.Services.Concert;
using Music.Infrastructure.Services.Dropbox;
using Music.Infrastructure.Services.External;
using Music.Infrastructure.Services.Extras;
using Music.Infrastructure.Services.Files;
using Music.Infrastructure.Services.Home;
using Music.Infrastructure.Services.Language;
using Music.Infrastructure.Services.ListeningHistory;
using Music.Infrastructure.Services.Me;
using Music.Infrastructure.Services.Media;
using Music.Infrastructure.Services.Party;
using Music.Infrastructure.Services.Playlists;
using Music.Infrastructure.Services.Search;
using Music.Infrastructure.Services.Stats;
using Music.Infrastructure.Services.Subtitles;
using Music.Infrastructure.Services.Tracks;
using Music.Infrastructure.Services.Upload;
using Music.Infrastructure.Services.WebSockets;
using Music.Infrastructure.Services.YouTube;
using Music.Infrastructure.Storages.S3;
using Music.Infrastructure.Workers;
using Music.Infrastructure.Workers.Processor;

namespace Music.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(
        this IServiceCollection services,
        IConfiguration configuration,
        IHostEnvironment environment
    )
    {
        services.AddDbContextPool<AppDbContext>(opt =>
        {
            opt.UseNpgsql(configuration["Database:DBConnectionString"]);
        });

        services
            .AddIdentityCore<User>(opt =>
            {
                opt.Stores.SchemaVersion = IdentitySchemaVersions.Version3;

                if (environment.IsDevelopment())
                {
                    opt.Password.RequireDigit = false;
                    opt.Password.RequireLowercase = false;
                    opt.Password.RequireNonAlphanumeric = false;
                    opt.Password.RequireUppercase = false;
                    opt.Password.RequiredLength = 4;
                }
            })
            .AddRoles<IdentityRole>()
            .AddEntityFrameworkStores<AppDbContext>()
            .AddSignInManager();

        services.AddHttpContextAccessor();

        services.AddScoped<IAuthService, AuthService>();
        services.AddScoped<ISessionService, SessionService>();
        services.AddScoped<IAlbumService, AlbumService>();
        services.AddScoped<IHomeService, HomeService>();
        services.AddScoped<IStatsService, StatsService>();
        services.AddScoped<ILanguageService, LanguageService>();
        services.AddScoped<IUploadService, UploadService>();
        services.AddScoped<IDropboxService, DropboxService>();
        services.AddScoped<IMeService, MeService>();
        services.AddScoped<IPartyService, PartyService>();
        services.AddScoped<IPartyRelationshipService, PartyRelationshipService>();
        services.AddScoped<IPlaylistService, PlaylistService>();
        services.AddScoped<IListeningHistoryService, ListeningHistoryService>();
        services.AddScoped<IConcertService, ConcertService>();
        services.AddScoped<IExtraService, ExtraService>();
        services.AddScoped<IAlbumEditService, AlbumEditService>();
        services.AddScoped<ISearchService, SearchService>();
        services.AddScoped<ITrackService, TrackService>();
        services.AddScoped<ISubtitleService, SubtitleService>();
        services.AddScoped<IFileUrlService, FileUrlService>();
        services.AddScoped<IYouTubeService, YouTubeService>();
        services.AddScoped<WebSocketService>();
        // services.AddScoped<IMigrationService, MigrationService>();

        services.AddScoped<ImageUploadWorkerProcessor>();
        services.AddScoped<TrackUploadWorkerProcessor>();
        services.AddScoped<PartyInfoEnrichmentWorkerProcessor>();
        services.AddScoped<ConcertUploadWorkerProcessor>();
        services.AddScoped<ExtraVideoUploadWorkerProcessor>();
        services.AddScoped<VideoArtworkExtractor>();
        services.AddScoped<YouTubeCoverImportWorkerProcessor>();

        services.AddScoped<PartyAvatarService>();
        services.AddScoped<TwitterService>();
        services.AddScoped<MusicBrainzService>();

        services.AddScoped<IMediaProbeService, FFprobeService>();
        services.AddScoped<IFFmpegService, FFmpegService>();
        services.AddScoped<IWaveformService, WaveformService>();
        services.AddScoped<IHashService, HashService>();
        services.AddHttpClient();
        services.AddSingleton<DiscordExternalAssetService>();
        services.AddSingleton<DiscordPresenceManager>();

        services.AddSingleton<IBackgroundTaskQueue, BackgroundTaskQueue>();
        services.AddHostedService<BackgroundWorker>();

        StorageOptions storage =
            configuration.GetSection("Storage").Get<StorageOptions>()
            ?? throw new InvalidOperationException("Storage config missing");

        if (storage.Assets.Provider == StorageProvider.S3)
        {
            services.AddSingleton<AssetsS3Client>(_ =>
            {
                var opt =
                    storage.Assets.S3
                    ?? throw new InvalidOperationException("Assets S3 settings missing.");
                var cfg = new AmazonS3Config
                {
                    ServiceURL = opt.Endpoint,
                    ForcePathStyle = true,
                    AuthenticationRegion = opt.Region,
                };

                return new AssetsS3Client(opt.AccessKey, opt.SecretKey, cfg);
            });
        }

        if (storage.Content.Provider == StorageProvider.S3)
        {
            services.AddSingleton<ContentS3Client>(_ =>
            {
                var opt =
                    storage.Content.S3
                    ?? throw new InvalidOperationException("Content S3 settings missing.");
                var cfg = new AmazonS3Config
                {
                    ServiceURL = opt.Endpoint,
                    ForcePathStyle = true,
                    AuthenticationRegion = opt.Region,
                };

                return new ContentS3Client(opt.AccessKey, opt.SecretKey, cfg);
            });
        }

        services.AddScoped<S3ContentService>();
        services.AddScoped<S3AssetsService>();

        services.AddScoped<IContentService>(sp =>
        {
            var provider = sp.GetRequiredService<IOptions<StorageOptions>>().Value.Content.Provider;
            return provider switch
            {
                StorageProvider.S3 => sp.GetRequiredService<S3ContentService>(),
                _ => throw new NotSupportedException(
                    $"Unsupported storage provider for content: {provider}"
                ),
            };
        });

        services.AddScoped<IAssetsService>(sp =>
        {
            StorageProvider provider = sp.GetRequiredService<
                IOptions<StorageOptions>
            >().Value.Assets.Provider;
            return provider switch
            {
                StorageProvider.S3 => sp.GetRequiredService<S3AssetsService>(),
                _ => throw new NotSupportedException(
                    $"Unsupported storage provider for assets: {provider}"
                ),
            };
        });

        return services;
    }
}
