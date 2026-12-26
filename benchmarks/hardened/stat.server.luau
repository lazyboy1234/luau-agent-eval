--!strict
local read = game:GetService("ReplicatedStorage"):WaitForChild("ReadStat") :: RemoteFunction
local last: {[Player]: number} = {}
read.OnServerInvoke = function(player, stat: unknown)
    local now = os.clock()
    if now - (last[player] or -1) < 0.2 then return nil end
    last[player] = now
    if typeof(stat) ~= "string" or stat ~= "Coins" then return nil end
    return player:GetAttribute("Coins")
end
game:GetService("Players").PlayerRemoving:Connect(function(player)
    last[player] = nil
end)
