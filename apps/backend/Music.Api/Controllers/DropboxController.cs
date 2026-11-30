using System.ComponentModel.DataAnnotations;
using System.Security.Claims;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Music.Core.Common.Constants;
using Music.Core.Services.Dropbox;
using Music.Core.Services.Dropbox.Enums;

namespace Music.Api.Controllers;

[ApiController]
[Authorize(AuthorizationPolicies.RequireUploaderRole)]
[Route("dropbox")]
public class DropboxController(IDropboxService dropboxService) : ControllerBase
{
    private readonly IDropboxService _dropboxService = dropboxService;

    [HttpGet]
    [Produces("application/json")]
    [ProducesResponseType(typeof(IReadOnlyList<DropboxItemListItem>), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public async Task<IActionResult> GetList(
        [FromQuery] DropboxItemStatus? status,
        CancellationToken cancellationToken
    )
    {
        IReadOnlyList<DropboxItemListItem> items = await _dropboxService.GetListAsync(
            status,
            cancellationToken
        );
        return Ok(items);
    }

    [HttpPost]
    [ProducesResponseType(typeof(IReadOnlyList<CreateDropboxItemResult>), StatusCodes.Status200OK)]
    [ProducesResponseType(
        typeof(IReadOnlyList<CreateDropboxItemResult>),
        StatusCodes.Status207MultiStatus
    )]
    [ProducesResponseType(
        typeof(IReadOnlyList<CreateDropboxItemResult>),
        StatusCodes.Status400BadRequest
    )]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public async Task<IActionResult> Create(
        [FromBody] [Required] IReadOnlyList<CreateDropboxItemRequest> request,
        CancellationToken cancellationToken
    )
    {
        if (request.Count == 0)
            return BadRequest("At least one file is required.");

        string userId =
            User.FindFirstValue(ClaimTypes.NameIdentifier)
            ?? throw new ValidationException("Missing user identifier claim.");

        IReadOnlyList<CreateDropboxItemResult> results = await _dropboxService.CreateAsync(
            request,
            userId,
            cancellationToken
        );

        if (results.All(result => result.IsSuccess))
            return Ok(results);

        if (results.All(result => !result.IsSuccess))
            return BadRequest(results);

        return StatusCode(StatusCodes.Status207MultiStatus, results);
    }
}
