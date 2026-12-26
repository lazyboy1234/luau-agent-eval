--!strict
return function(remote: RemoteFunction)
    remote.OnServerInvoke = function(player)
        return player.UserId
    end
end
