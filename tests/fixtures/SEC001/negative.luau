--!strict
return function(remote: RemoteEvent, limiter)
    return remote.OnServerEvent:Connect(function(player, quantity: unknown)
        if not limiter:Allow(player) then return end
        if typeof(quantity) ~= "number" then return end
        if quantity ~= quantity or quantity < 1 or quantity > 4 then return end
        player:SetAttribute("Order", quantity)
    end)
end
