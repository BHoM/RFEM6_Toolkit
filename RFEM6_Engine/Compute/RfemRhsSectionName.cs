/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System.ComponentModel;
using BH.oM.Base.Attributes;

namespace BH.Engine.Adapters.RFEM6
{
    public static partial class Compute
    {
        /***************************************************/
        /**** Public Methods                            ****/
        /***************************************************/

        [Description("Builds an RFEM parametric RHS (box) name from BHoM lengths in metres.")]
        [Input("height", "Overall height h.")]
        [Input("width", "Overall width b.")]
        [Input("thickness", "Wall thickness t.")]
        [Input("outerRadius", "Outer corner radius ro.")]
        [Input("innerRadius", "Inner corner radius ri.")]
        [Output("rfemName", "RFEM cross-section name, for example RHS 750/500/15/15/12/H.")]
        public static string RfemRhsSectionName(
            double height,
            double width,
            double thickness,
            double outerRadius,
            double innerRadius)
        {
            return $"RHS {LengthMillimetresText(height)}/{LengthMillimetresText(width)}/{LengthMillimetresText(thickness)}/{LengthMillimetresText(outerRadius)}/{LengthMillimetresText(innerRadius)}/{DefaultHotColdFlag}";
        }

        /***************************************************/
    }
}

