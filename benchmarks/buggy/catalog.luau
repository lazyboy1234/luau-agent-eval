--!strict
local http = game:GetService("HttpService")
return function()
    return http:JSONDecode(http:GetAsync("https://example.org/catalog.json"))
end
