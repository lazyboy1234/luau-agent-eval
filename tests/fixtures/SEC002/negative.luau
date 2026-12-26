--!strict
return function(remote: RemoteFunction)
    local nextCall: {[Player]: number} = {}
    remote.OnServerInvoke = function(player)
        if (nextCall[player] or 0) > os.clock() then return nil end
        nextCall[player] = os.clock() + 1
        return player.UserId
    end
    game:GetService("Players").PlayerRemoving:Connect(function(player)
        nextCall[player] = nil
    end)
end
