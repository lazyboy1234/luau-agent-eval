--!strict
return function(store: DataStore)
    return pcall(function() store:RemoveAsync("Mode") end)
end
