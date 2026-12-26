local changed = workspace:GetAttributeChangedSignal("Round")
local connection = changed:connect(function()
    local round = workspace:GetAttribute("Round") :: any
    print(round)
end)
script.Destroying:Once(function() connection:Disconnect() end)
