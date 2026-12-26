--!strict
local read = game:GetService("ReplicatedStorage"):WaitForChild("ReadStat") :: RemoteFunction
read.OnServerInvoke = function(player, stat)
    return player:GetAttribute(stat)
end
