--!strict
local service = game:GetService("HttpService")
return pcall(function()
    return service:GetAsync("https://example.org/status")
end)
