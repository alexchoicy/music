using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;
using Music.Core.Entities;
using Music.Infrastructure.Entities;

namespace Music.Infrastructure.Data.Configurations;

public class DropboxItemConfiguration : IEntityTypeConfiguration<DropboxItem>
{
    public void Configure(EntityTypeBuilder<DropboxItem> builder)
    {
        builder.ToTable("DropboxItems");

        builder.HasKey(item => item.Id);

        builder.Property(item => item.Id).ValueGeneratedOnAdd();

        builder.Property(item => item.Status).IsRequired();

        builder.ComplexProperty(item => item.Metadata, metadata => metadata.ToJson());

        builder
            .HasOne(item => item.AudioFile)
            .WithMany(file => file.DropboxItems)
            .HasForeignKey(item => item.AudioFileId)
            .OnDelete(DeleteBehavior.Restrict);

        builder
            .HasOne(item => item.CoverFile)
            .WithMany()
            .HasForeignKey(item => item.CoverFileId)
            .OnDelete(DeleteBehavior.SetNull);

        builder
            .HasOne<User>()
            .WithMany(user => user.DropboxItems)
            .HasForeignKey(item => item.UploadedByUserId)
            .OnDelete(DeleteBehavior.Restrict);

        builder.HasIndex(item => item.AudioFileId).IsUnique();
        builder.HasIndex(item => item.CoverFileId);
        builder.HasIndex(item => item.Status);
        builder.HasIndex(item => item.UploadedByUserId);
        builder.HasIndex(item => item.CreatedAt);
    }
}
