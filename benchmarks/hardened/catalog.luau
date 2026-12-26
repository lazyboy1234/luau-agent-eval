--!strict
local http = game:GetService("HttpService")
return function(): unknown
    local ok, catalog = pcall(function()
        return http:JSONDecode(http:GetAsync("https://example.org/catalog.json"))
    end)
    if not ok then return nil end
    return catalog
end
