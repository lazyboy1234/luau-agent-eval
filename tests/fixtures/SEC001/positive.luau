--!strict
return function(remote: RemoteEvent, limiter)
    return remote.OnServerEvent:Connect(function(player, quantity: number)
        if not limiter:Allow(player) then return end
        player:SetAttribute("Order", quantity)
    end)
end
