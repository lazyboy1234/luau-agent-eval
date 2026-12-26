--!strict
local changed = workspace:GetAttributeChangedSignal("Round")
local connection = changed:Connect(function()
    local round = workspace:GetAttribute("Round")
    if typeof(round) == "string" then print(round) end
end)
script.Destroying:Once(function() connection:Disconnect() end)
