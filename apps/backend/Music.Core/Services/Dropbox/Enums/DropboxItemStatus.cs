using System.Text.Json.Serialization;

namespace Music.Core.Services.Dropbox.Enums;

[JsonConverter(typeof(JsonStringEnumConverter))]
public enum DropboxItemStatus
{
    Pending = 0,
    Resolved = 1,
}
