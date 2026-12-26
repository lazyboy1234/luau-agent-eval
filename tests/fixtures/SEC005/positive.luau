--!strict
return function(prompt: RemoteFunction, player: Player)
    return prompt:InvokeClient(player)
end
