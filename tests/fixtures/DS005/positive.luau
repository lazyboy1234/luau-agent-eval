--!strict
return function(store: DataStore)
    return pcall(function() store:SetAsync("Mode", nil) end)
end
